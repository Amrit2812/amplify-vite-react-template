"""SecondOpinion — RIA-hosted MF & life-insurance review app (FastAPI)."""
from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import advice
from . import auth as A
from . import config as C
from .aa.base import AAClient, ConsentRequest
from .aa.mock_client import MockAAClient
from .aa.normalizer import load_scheme_master
from .db import ActionStatus, Client, Database, FeeAgreement, User, utcnow
from .engine.illustration import library as insurance_library
from .providers import ProviderError, bureau_provider, pan_provider, sms_sender, validate_pan
from .settings import Settings

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

DISCLAIMER = (
    "Prepared by a SEBI-registered Investment Adviser on the basis of data fetched with your consent "
    "through an RBI-licensed Account Aggregator. Projections use assumed returns and current tax law "
    f"({C.TAX_RULES_VERSION}); actual outcomes will differ. Mutual fund investments are subject to market "
    "risks; read all scheme-related documents carefully. Insurance decisions should be taken only after "
    "replacement cover, if needed, is in force. This report is advice for the named client only."
)


# --- request bodies -----------------------------------------------------------------------------
class MobileIn(BaseModel):
    mobile: str


class OtpVerifyIn(BaseModel):
    mobile: str
    otp: str


class GoogleIn(BaseModel):
    credential: str


class AppleIn(BaseModel):
    id_token: str
    name: str | None = None


class PanIn(BaseModel):
    pan: str
    consent: bool = Field(description="Client authorises PAN verification and a credit-bureau pull")


class Loan(BaseModel):
    type: str
    lender: str | None = None
    outstanding: float = Field(ge=0)
    emi: float = 0


class ProfileUpdate(BaseModel):
    name: str | None = None
    dob: date | None = None
    annual_income: float | None = Field(None, ge=0)
    tax_regime: Literal["NEW", "OLD"] | None = None
    risk_profile: Literal["CONSERVATIVE", "MODERATE", "AGGRESSIVE"] | None = None
    horizon_years: int | None = Field(None, ge=1, le=40)
    dependents: int | None = Field(None, ge=0, le=12)
    loans: list[Loan] | None = None
    existing_term_cover: float | None = Field(None, ge=0)
    realised_equity_ltcg_this_fy: float | None = None


class PolicyUpdate(BaseModel):
    """Data the client/advisor adds to improve accuracy (AA feeds rarely carry it)."""
    product_code: str | None = None
    plan_number: str | None = None
    entry_age: int | None = None
    accrued_bonus: float | None = None
    bonus_rate: float | None = None
    surrender_value: float | None = None
    loan_outstanding: float | None = None


class UnlockIn(BaseModel):
    accept: bool
    terms_version: str


class ActionIn(BaseModel):
    done: bool = True


class PrefsIn(BaseModel):
    funds_view: Literal["returns", "issues"] | None = None


class NoteIn(BaseModel):
    advisor: str
    note: str


# --- app ----------------------------------------------------------------------------------------
def create_app(aa: AAClient | None = None, database_url: str | None = None, settings: Settings | None = None,
               today: date | None = None) -> FastAPI:
    app = FastAPI(title="SecondOpinion — MF & Insurance Review", version="0.2.0")
    s = app.state.settings = settings or Settings()
    app.state.aa = aa or MockAAClient()
    app.state.db = Database(database_url)
    app.state.schemes = load_scheme_master()
    app.state.verify = {"google": A.verify_google, "apple": A.verify_apple}   # replaceable in tests
    as_of = lambda: today or date.today()                                     # noqa: E731

    def db_session():
        with app.state.db.session() as sess:
            yield sess

    def current_user(request: Request, db: Session = Depends(db_session)) -> User:
        u = A.user_from_request(db, request)
        if not u:
            raise HTTPException(401, "Please sign in.")
        return u

    def client_of(db: Session, u: User) -> Client:
        c = db.scalars(select(Client).where(Client.user_id == u.id)).first()
        if not c:
            c = Client(user_id=u.id, profile={}, policy_updates={}, notes=[], prefs={})
            db.add(c)
            db.flush()
        return c

    def audit(db: Session, u: User | None, event: str, payload: dict | None = None, actor: str = "client"):
        app.state.db.audit(db, u.id if u else None, event, payload, actor)

    def agreement(db: Session, c: Client) -> FeeAgreement | None:
        return db.scalars(select(FeeAgreement).where(FeeAgreement.client_id == c.id)
                          .order_by(FeeAgreement.id.desc())).first()

    def me_payload(db: Session, u: User) -> dict:
        c = client_of(db, u)
        ag = agreement(db, c)
        return dict(user=dict(id=u.id, mobile=u.mobile, email=u.email, display_name=u.display_name,
                              mobile_verified=bool(u.mobile_verified_at), via=[k for k, v in
                              (("mobile", u.mobile_verified_at), ("google", u.google_sub), ("apple", u.apple_sub)) if v]),
                    next_step=advice.next_step(u, c), profile=advice.profile_view(c, as_of()),
                    bureau=c.bureau, kyc=dict(c.kyc, pan_masked=c.pan_masked) if c.kyc else None,
                    has_data=bool(c.fi_raw), fetched_at=c.fi_fetched_at.isoformat() if c.fi_fetched_at else None,
                    unlocked=bool(ag), prefs=c.prefs or {},
                    ria=dict(name=s.ria_name, reg_no=s.ria_reg_no))

    # ---------------- auth ----------------
    @app.get("/api/auth/config")
    def auth_config():
        return dict(demo_mode=s.demo_mode, google_client_id=s.google_client_id, apple_client_id=s.apple_client_id,
                    apple_redirect_uri=s.apple_redirect_uri, ria=dict(name=s.ria_name, reg_no=s.ria_reg_no))

    @app.post("/api/auth/otp/send")
    def otp_send(body: MobileIn, db: Session = Depends(db_session)):
        mobile = A.clean_mobile(body.mobile)
        code, resend = A.issue_otp(db, s, mobile)
        sender = sms_sender(s)
        try:
            sender.send_otp(mobile, code)
        except ProviderError as e:
            raise HTTPException(502, str(e))
        db.commit()
        out = dict(sent=True, resend_in=resend, mobile_masked=f"{mobile[:2]}xxxxx{mobile[-3:]}")
        if sender.shows_code_on_screen:
            out["demo_otp"] = code
        return out

    @app.post("/api/auth/otp/verify")
    def otp_verify(body: OtpVerifyIn, request: Request, response: Response, db: Session = Depends(db_session)):
        mobile = A.clean_mobile(body.mobile)
        A.check_otp(db, s, mobile, body.otp)
        me = A.user_from_request(db, request)
        owner = db.scalars(select(User).where(User.mobile == mobile)).first()
        if me and not me.mobile_verified_at:                 # signed in with Google/Apple: link the mobile
            if owner and owner.id != me.id:
                db.commit()
                raise HTTPException(409, "This mobile number is already registered. Sign in with it instead.")
            me.mobile, me.mobile_verified_at = mobile, utcnow()
            audit(db, me, "mobile_linked", {"mobile": mobile[-4:]})
            db.commit()
            return me_payload(db, me)
        u = owner
        if not u:
            u = User(mobile=mobile)
            db.add(u)
            db.flush()
            audit(db, u, "user_registered", {"via": "mobile_otp"})
        u.mobile_verified_at = u.mobile_verified_at or utcnow()
        A.start_session(db, s, u, request, response)
        audit(db, u, "signed_in", {"via": "mobile_otp"})
        db.commit()
        return me_payload(db, u)

    def social_login(kind: str, ident: dict, request: Request, response: Response, db: Session):
        col = User.google_sub if kind == "google" else User.apple_sub
        u = db.scalars(select(User).where(col == ident["sub"])).first()
        if not u:
            u = User(email=ident.get("email"), display_name=ident.get("name"))
            setattr(u, f"{kind}_sub", ident["sub"])
            db.add(u)
            db.flush()
            audit(db, u, "user_registered", {"via": kind})
        A.start_session(db, s, u, request, response)
        audit(db, u, "signed_in", {"via": kind})
        db.commit()
        return me_payload(db, u)

    @app.post("/api/auth/google")
    def google_login(body: GoogleIn, request: Request, response: Response, db: Session = Depends(db_session)):
        if not s.google_client_id:
            raise HTTPException(501, "Google sign-in is not set up yet.")
        try:
            ident = app.state.verify["google"](body.credential, s.google_client_id)
        except Exception:
            raise HTTPException(401, "Google sign-in failed. Please try again.")
        return social_login("google", ident, request, response, db)

    @app.post("/api/auth/apple")
    def apple_login(body: AppleIn, request: Request, response: Response, db: Session = Depends(db_session)):
        if not s.apple_client_id:
            raise HTTPException(501, "Apple sign-in is not set up yet.")
        try:
            ident = app.state.verify["apple"](body.id_token, s.apple_client_id)
        except Exception:
            raise HTTPException(401, "Apple sign-in failed. Please try again.")
        ident["name"] = body.name            # Apple sends the name only on the first sign-in, outside the token
        return social_login("apple", ident, request, response, db)

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response, db: Session = Depends(db_session)):
        A.end_session(db, request, response)
        db.commit()
        return {"ok": True}

    # ---------------- me / onboarding ----------------
    @app.get("/api/me")
    def me(u: User = Depends(current_user), db: Session = Depends(db_session)):
        out = me_payload(db, u)
        db.commit()
        return out

    @app.post("/api/me/pan")
    def pan_fetch(body: PanIn, u: User = Depends(current_user), db: Session = Depends(db_session)):
        if not body.consent:
            raise HTTPException(422, "Please tick the consent box so we can fetch your details.")
        try:
            pan = validate_pan(body.pan)
        except ProviderError as e:
            raise HTTPException(422, str(e))
        c = client_of(db, u)
        h = s.hmac(pan, "pan")
        if db.scalars(select(Client).where(Client.pan_hash == h, Client.id != c.id)).first():
            raise HTTPException(409, "This PAN is already registered with another account.")
        kyc = pan_provider(s).fetch(pan)
        bureau = bureau_provider(s).fetch(pan, kyc["name"], kyc["dob"], u.mobile)
        c.pan_hash, c.pan_enc, c.pan_masked = h, s.encrypt(pan), f"{pan[:2]}xxxxx{pan[-3:]}"
        c.kyc, c.bureau = kyc, bureau
        prof = dict(c.profile or {})
        prof.update(name=kyc["name"], dob=kyc["dob"], tax_regime=prof.get("tax_regime") or "NEW")
        if prof.get("income_source") != "you":
            prof.update(annual_income=bureau["income_estimate"], income_source="credit bureau estimate")
        if not prof.get("loans_edited"):
            prof["loans"] = bureau["loans"]
        c.profile = prof
        audit(db, u, "pan_and_bureau_fetched", {"pan": c.pan_masked, "bureau_score": bureau.get("score"),
                                                "source": kyc.get("source")})
        db.commit()
        return me_payload(db, u)

    @app.put("/api/me/profile")
    def update_profile(body: ProfileUpdate, u: User = Depends(current_user), db: Session = Depends(db_session)):
        c = client_of(db, u)
        changes = body.model_dump(exclude_unset=True, mode="json")
        prof = dict(c.profile or {}) | changes
        if "annual_income" in changes:
            prof["income_source"] = "you"
        if "loans" in changes:
            prof["loans_edited"] = True
        c.profile = prof
        audit(db, u, "profile_updated", changes)
        db.commit()
        return me_payload(db, u)

    @app.put("/api/me/prefs")
    def update_prefs(body: PrefsIn, u: User = Depends(current_user), db: Session = Depends(db_session)):
        c = client_of(db, u)
        c.prefs = dict(c.prefs or {}) | body.model_dump(exclude_none=True)
        db.commit()
        return c.prefs

    # ---------------- Account Aggregator ----------------
    @app.post("/api/me/consent")
    def request_consent(u: User = Depends(current_user), db: Session = Depends(db_session)):
        if not u.mobile_verified_at:
            raise HTTPException(409, "Verify your mobile number first.")
        c = client_of(db, u)
        req = ConsentRequest(customer_vua=f"{u.mobile}@onemoney")
        st = app.state.aa.create_consent(req)
        c.consent = dict(st.__dict__, vua=req.customer_vua)
        audit(db, u, "consent_requested", {"vua": req.customer_vua, "handle": st.handle, "fi_types": req.fi_types})
        db.commit()
        return c.consent

    def consent_state(c: Client):
        if not c.consent:
            return None
        try:
            st = app.state.aa.consent_status(c.consent["handle"])
        except KeyError:
            return None                                       # simulator restarted; ask again
        return st

    @app.get("/api/me/consent")
    def consent_status(u: User = Depends(current_user), db: Session = Depends(db_session)):
        st = consent_state(client_of(db, u))
        if not st:
            raise HTTPException(404, "No consent requested")
        return st.__dict__

    @app.post("/aa-sim/approve")
    def simulate_approval(handle: str, approve: bool = True):
        if not isinstance(app.state.aa, MockAAClient):
            raise HTTPException(404)
        return app.state.aa.approve(handle, approve).__dict__

    @app.post("/api/me/fetch")
    def fetch(u: User = Depends(current_user), db: Session = Depends(db_session)):
        c = client_of(db, u)
        st = consent_state(c)
        if not st or st.status != "ACTIVE":
            raise HTTPException(409, "Consent is not active yet")
        raw = app.state.aa.fetch(st.consent_id)
        c.fi_raw, c.fi_fetched_at = raw, utcnow()
        data = advice.load_data(c, app.state.schemes, as_of())
        audit(db, u, "fi_data_fetched", {"consent_id": st.consent_id, "accounts": len(raw),
                                         "sha256": hashlib.sha256(repr(raw).encode()).hexdigest()})
        db.commit()
        return {"mutual_fund_holdings": len(data["holdings"]), "insurance_policies": len(data["policies"]),
                "warnings": data["warnings"]}

    # ---------------- report, fee, plan ----------------
    def plan_state(db: Session, c: Client, report: dict, ag: FeeAgreement | None) -> dict:
        acts = advice.plan_actions(report)
        done = {a.action_key: a.done_at for a in db.scalars(select(ActionStatus).where(ActionStatus.client_id == c.id))}
        for a in acts:
            a["done_at"] = done[a["key"]].isoformat() if a["key"] in done else None
        n_done = sum(1 for a in acts if a["done_at"])
        if ag and ag.status == "ACCEPTED" and acts and n_done == len(acts):
            ag.status, ag.due_at = "DUE", utcnow()
        return dict(actions=acts, done=n_done, total=len(acts))

    def report_for(db: Session, u: User) -> tuple[Client, dict]:
        c = client_of(db, u)
        if not c.fi_raw:
            raise HTTPException(409, "No data fetched yet")
        return c, advice.full_report(c, app.state.schemes, as_of())

    @app.get("/api/me/report")
    def report(u: User = Depends(current_user), db: Session = Depends(db_session)):
        c, full = report_for(db, u)
        ag = agreement(db, c)
        quote = advice.fee_quote(full, s)
        out = full if ag else advice.redact(full)
        out["disclaimer"] = DISCLAIMER
        out["access"] = dict(locked=not ag, quote=quote, agreement=dict(
            fee_amount=ag.fee_amount, status=ag.status, accepted_at=ag.accepted_at.isoformat(),
            savings_base=ag.savings_base, terms_version=ag.terms_version) if ag else None)
        if ag:
            out["plan"] = plan_state(db, c, full, ag)
        audit(db, u, "report_generated", {"as_of": as_of(), "locked": not ag,
                                          "annual_ter_saving": full["switch_plan"]["annual_ter_saving"],
                                          "policy_recommendations": {p["policy_number"]: p["recommendation"]
                                                                     for p in full["insurance"]["policies"]}})
        db.commit()
        return out

    @app.post("/api/me/unlock")
    def unlock(body: UnlockIn, request: Request, u: User = Depends(current_user), db: Session = Depends(db_session)):
        if not body.accept:
            raise HTTPException(422, "Please accept the fee terms to unlock your plan.")
        if body.terms_version != s.fee_terms_version:
            raise HTTPException(409, "The fee terms have changed. Please review them again.")
        c, full = report_for(db, u)
        if agreement(db, c):
            return {"ok": True}
        q = advice.fee_quote(full, s)
        db.add(FeeAgreement(client_id=c.id, savings_base=q["savings_base"], fee_pct=q["fee_pct"], fee_cap=q["fee_cap"],
                            fee_amount=q["fee"], terms_version=s.fee_terms_version,
                            accepted_ip=request.client.host if request.client else None))
        audit(db, u, "fee_agreement_accepted", q)
        db.commit()
        return {"ok": True}

    @app.put("/api/me/actions/{key:path}")
    def mark_action(key: str, body: ActionIn, u: User = Depends(current_user), db: Session = Depends(db_session)):
        c, full = report_for(db, u)
        ag = agreement(db, c)
        if not ag:
            raise HTTPException(402, "Unlock your plan first.")
        if key not in {a["key"] for a in advice.plan_actions(full)}:
            raise HTTPException(404, "Unknown step")
        row = db.scalars(select(ActionStatus).where(ActionStatus.client_id == c.id, ActionStatus.action_key == key)).first()
        if body.done and not row:
            db.add(ActionStatus(client_id=c.id, action_key=key))
        elif not body.done and row:
            db.delete(row)
        db.flush()
        audit(db, u, "action_marked", {"action": key, "done": body.done})
        state = plan_state(db, c, full, ag)
        db.commit()
        return dict(state, fee_status=ag.status)

    @app.patch("/api/me/policies/{policy_number}")
    def update_policy(policy_number: str, body: PolicyUpdate, u: User = Depends(current_user),
                      db: Session = Depends(db_session)):
        c = client_of(db, u)
        if not c.fi_raw:
            raise HTTPException(409, "No data fetched yet")
        if policy_number not in {p.policy_number for p in advice.load_data(c, app.state.schemes, as_of())["policies"]}:
            raise HTTPException(404, "Unknown policy")
        changes = body.model_dump(exclude_none=True)
        if "product_code" in changes and changes["product_code"] not in {
                x["code"] for x in insurance_library()["products"]}:
            raise HTTPException(422, "Unknown product_code")
        if "surrender_value" in changes:
            changes["surrender_value_is_estimate"] = False
        c.policy_updates = dict(c.policy_updates or {}) | {
            policy_number: dict((c.policy_updates or {}).get(policy_number, {})) | changes}
        audit(db, u, "policy_enriched", {"policy": policy_number, **changes})
        db.commit()
        return {"ok": True}

    @app.get("/api/me/audit")
    def audit_trail(u: User = Depends(current_user), db: Session = Depends(db_session)):
        return app.state.db.history(db, u.id)

    @app.get("/api/insurance/products")
    def insurance_products():
        lib = insurance_library()
        return dict(as_of=lib["as_of"], pending_verification=lib["pending_verification"],
                    products=[dict(code=p["code"], name=p["name"], insurer=p["insurer"],
                                   plan_numbers=p["plan_numbers"], notes=p.get("notes")) for p in lib["products"]])

    # ---------------- adviser (token-protected) ----------------
    def admin(request: Request) -> None:
        tok = request.headers.get("x-admin-token")
        if not s.admin_token or tok != s.admin_token:
            raise HTTPException(403)

    @app.post("/api/admin/users/{user_id}/notes", dependencies=[Depends(admin)])
    def add_note(user_id: int, body: NoteIn, db: Session = Depends(db_session)):
        u = db.get(User, user_id)
        if not u:
            raise HTTPException(404)
        c = client_of(db, u)
        c.notes = list(c.notes or []) + [body.model_dump()]
        audit(db, u, "advisor_note", body.model_dump(), actor=body.advisor)
        db.commit()
        return {"ok": True}

    @app.post("/api/admin/users/{user_id}/fee-paid", dependencies=[Depends(admin)])
    def fee_paid(user_id: int, payment_ref: str, db: Session = Depends(db_session)):
        u = db.get(User, user_id)
        c = u and db.scalars(select(Client).where(Client.user_id == u.id)).first()
        ag = c and agreement(db, c)
        if not ag:
            raise HTTPException(404)
        ag.status, ag.paid_at, ag.payment_ref = "PAID", utcnow(), payment_ref
        audit(db, u, "fee_paid", {"payment_ref": payment_ref, "amount": ag.fee_amount}, actor="advisor")
        db.commit()
        return {"ok": True}

    # ---------------- static app ----------------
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
