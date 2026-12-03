"""SecondOpinion — RIA-hosted MF & life-insurance review app (FastAPI)."""
from __future__ import annotations

import hashlib
import os
import uuid
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config as C
from .aa.base import AAClient, ConsentRequest
from .aa.mock_client import MockAAClient
from .aa.normalizer import load_scheme_master, normalise
from .audit import AuditLog
from .engine.illustration import library as insurance_library
from .engine.insurance import review_insurance
from .engine.portfolio_review import review as review_portfolio
from .engine.switch_strategy import SwitchPlanner
from .models import ClientProfile

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

DISCLAIMER = (
    "Prepared by a SEBI-registered Investment Adviser on the basis of data fetched with your consent "
    "through an RBI-licensed Account Aggregator. Projections use assumed returns and current tax law "
    f"({C.TAX_RULES_VERSION}); actual outcomes will differ. Mutual fund investments are subject to market "
    "risks; read all scheme-related documents carefully. Insurance decisions should be taken only after "
    "replacement cover, if needed, is in force. This report is advice for the named client only."
)


class ConsentIn(BaseModel):
    vua: str


class PolicyUpdate(BaseModel):
    """Data the client/advisor adds to improve accuracy (AA feeds rarely carry it)."""
    product_code: str | None = None
    plan_number: str | None = None
    entry_age: int | None = None
    accrued_bonus: float | None = None     # vested bonus from the latest bonus statement
    bonus_rate: float | None = None        # per 1000 SA, if known
    surrender_value: float | None = None   # insurer's surrender quote as of today
    loan_outstanding: float | None = None


class NoteIn(BaseModel):
    advisor: str
    note: str


def create_app(aa: AAClient | None = None, audit: AuditLog | None = None) -> FastAPI:
    app = FastAPI(title="SecondOpinion — MF & Insurance Review", version="0.1.0")
    app.state.aa = aa or MockAAClient()
    app.state.audit = audit or AuditLog()
    app.state.schemes = load_scheme_master()
    app.state.clients = {}   # client_id -> dict(profile, consent, data, notes)

    def get_client(cid: str) -> dict:
        if cid not in app.state.clients:
            raise HTTPException(404, "Unknown client")
        return app.state.clients[cid]

    @app.post("/api/clients")
    def create_client(profile: ClientProfile):
        cid = uuid.uuid4().hex[:12]
        app.state.clients[cid] = dict(profile=profile, consent=None, data=None, notes=[])
        app.state.audit.log(cid, "client_created", profile.model_dump())
        return {"client_id": cid}

    @app.put("/api/clients/{cid}/profile")
    def update_profile(cid: str, profile: ClientProfile):
        c = get_client(cid)
        c["profile"] = profile
        app.state.audit.log(cid, "profile_updated", profile.model_dump())
        return {"ok": True}

    @app.post("/api/clients/{cid}/consent")
    def request_consent(cid: str, body: ConsentIn):
        c = get_client(cid)
        st = app.state.aa.create_consent(ConsentRequest(customer_vua=body.vua))
        c["consent"] = st
        app.state.audit.log(cid, "consent_requested", {"vua": body.vua, "handle": st.handle,
                                                        "fi_types": ConsentRequest(customer_vua=body.vua).fi_types})
        return st.__dict__

    @app.get("/api/clients/{cid}/consent")
    def consent_status(cid: str):
        c = get_client(cid)
        if not c["consent"]:
            raise HTTPException(400, "No consent requested")
        st = app.state.aa.consent_status(c["consent"].handle)
        c["consent"] = st
        return st.__dict__

    @app.post("/aa-sim/approve")
    def simulate_approval(handle: str, approve: bool = True):
        if not isinstance(app.state.aa, MockAAClient):
            raise HTTPException(404)
        return app.state.aa.approve(handle, approve).__dict__

    @app.post("/api/clients/{cid}/fetch")
    def fetch(cid: str, as_of: date | None = None):
        c = get_client(cid)
        st = c["consent"] and app.state.aa.consent_status(c["consent"].handle)
        if not st or st.status != "ACTIVE":
            raise HTTPException(409, "Consent is not active yet")
        raw = app.state.aa.fetch(st.consent_id)
        c["data"] = normalise(raw, app.state.schemes, as_of or date.today())
        digest = hashlib.sha256(repr(raw).encode()).hexdigest()
        app.state.audit.log(cid, "fi_data_fetched", {"consent_id": st.consent_id, "accounts": len(raw),
                                                     "sha256": digest})
        return {"mutual_fund_holdings": len(c["data"]["holdings"]),
                "insurance_policies": len(c["data"]["policies"]),
                "warnings": c["data"]["warnings"]}

    @app.get("/api/clients/{cid}/report")
    def report(cid: str, as_of: date | None = None):
        c = get_client(cid)
        if not c["data"]:
            raise HTTPException(409, "No data fetched yet")
        today = as_of or date.today()
        prof: ClientProfile = c["profile"]
        holdings, policies = c["data"]["holdings"], c["data"]["policies"]
        out = dict(
            client=prof.model_dump(), as_of=today.isoformat(),
            portfolio=review_portfolio(holdings, prof, app.state.schemes),
            switch_plan=SwitchPlanner(prof, app.state.schemes, today).plan(holdings),
            insurance=review_insurance(policies, prof, today),
            data_warnings=c["data"]["warnings"], advisor_notes=c["notes"], disclaimer=DISCLAIMER,
        )
        app.state.audit.log(cid, "report_generated", {
            "as_of": today, "annual_ter_saving": out["switch_plan"]["annual_ter_saving"],
            "policy_recommendations": {p["policy_number"]: p["recommendation"] for p in out["insurance"]["policies"]}})
        return out

    @app.get("/api/insurance/products")
    def insurance_products():
        lib = insurance_library()
        return dict(as_of=lib["as_of"], pending_verification=lib["pending_verification"],
                    products=[dict(code=p["code"], name=p["name"], insurer=p["insurer"],
                                   plan_numbers=p["plan_numbers"], notes=p.get("notes")) for p in lib["products"]])

    @app.patch("/api/clients/{cid}/policies/{policy_number}")
    def update_policy(cid: str, policy_number: str, body: PolicyUpdate):
        c = get_client(cid)
        if not c["data"]:
            raise HTTPException(409, "No data fetched yet")
        pols = c["data"]["policies"]
        idx = next((i for i, p in enumerate(pols) if p.policy_number == policy_number), None)
        if idx is None:
            raise HTTPException(404, "Unknown policy")
        changes = body.model_dump(exclude_none=True)
        if "product_code" in changes and changes["product_code"] not in {
                x["code"] for x in insurance_library()["products"]}:
            raise HTTPException(422, "Unknown product_code")
        if "surrender_value" in changes:
            changes["surrender_value_is_estimate"] = False
        pols[idx] = pols[idx].model_copy(update=changes)
        app.state.audit.log(cid, "policy_enriched", {"policy": policy_number, **changes})
        return {"ok": True}

    @app.post("/api/clients/{cid}/notes")
    def add_note(cid: str, body: NoteIn):
        c = get_client(cid)
        c["notes"].append(body.model_dump())
        app.state.audit.log(cid, "advisor_note", body.model_dump(), actor=body.advisor)
        return {"ok": True}

    @app.get("/api/clients/{cid}/audit")
    def audit(cid: str):
        get_client(cid)
        return app.state.audit.history(cid)

    if FRONTEND.exists():
        app.mount("/static", StaticFiles(directory=FRONTEND), name="static")

        @app.get("/")
        def index():
            return FileResponse(FRONTEND / "index.html")

        @app.get("/sw.js")
        def service_worker():   # served from root so its scope covers the whole app
            return FileResponse(FRONTEND / "sw.js", media_type="application/javascript")

    return app


app = create_app()
