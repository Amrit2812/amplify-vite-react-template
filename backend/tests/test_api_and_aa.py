import base64
import json
import os
from datetime import date

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi.testclient import TestClient

from app.aa.rebit_client import decrypt_fi
from app.advice import slab_rate
from app.main import create_app
from app.settings import Settings

TODAY = date(2026, 12, 3)


def make(tmp_path, **kw):
    s = Settings(secret="test-secret", demo_mode=True, **kw)
    app = create_app(database_url=f"sqlite:///{tmp_path}/t.db", settings=s, today=TODAY)
    return app, TestClient(app)


def login(c, mobile="9876543210"):
    r = c.post("/api/auth/otp/send", json={"mobile": mobile}).json()
    return c.post("/api/auth/otp/verify", json={"mobile": mobile, "otp": r["demo_otp"]})


def onboard(c, pan="ABCPS1234K"):
    assert login(c).json()["next_step"] == "pan"
    me = c.post("/api/me/pan", json={"pan": pan, "consent": True}).json()
    assert me["next_step"] == "risk"
    me = c.put("/api/me/profile", json={"risk_profile": "MODERATE"}).json()
    assert me["next_step"] == "connect"
    st = c.post("/api/me/consent").json()
    assert st["vua"] == "9876543210@onemoney"
    c.post(f"/aa-sim/approve?handle={st['handle']}&approve=true")
    assert c.post("/api/me/fetch").json()["insurance_policies"] == 7
    return c.get("/api/me").json()


def test_otp_signin_and_guards(tmp_path):
    _, c = make(tmp_path)
    assert c.get("/api/me").status_code == 401
    assert c.post("/api/auth/otp/send", json={"mobile": "12345"}).status_code == 422
    r = c.post("/api/auth/otp/send", json={"mobile": "9876543210"}).json()
    assert len(r["demo_otp"]) == 6
    assert c.post("/api/auth/otp/send", json={"mobile": "9876543210"}).status_code == 429   # resend cool-down
    wrong = "000000" if r["demo_otp"] != "000000" else "111111"
    assert c.post("/api/auth/otp/verify", json={"mobile": "9876543210", "otp": wrong}).status_code == 400
    me = c.post("/api/auth/otp/verify", json={"mobile": "9876543210", "otp": r["demo_otp"]}).json()
    assert me["user"]["mobile_verified"] and me["next_step"] == "pan"
    # code is single-use
    assert c.post("/api/auth/otp/verify", json={"mobile": "9876543210", "otp": r["demo_otp"]}).status_code == 400
    c.post("/api/auth/logout")
    assert c.get("/api/me").status_code == 401


def test_google_signin_then_link_mobile(tmp_path):
    app, c = make(tmp_path, google_client_id="gid")
    app.state.verify["google"] = lambda tok, cid: dict(sub="g-1", email="a@example.com", name="Asha S")
    me = c.post("/api/auth/google", json={"credential": "x"}).json()
    assert me["next_step"] == "mobile" and me["user"]["email"] == "a@example.com"
    r = c.post("/api/auth/otp/send", json={"mobile": "9000000001"}).json()
    me = c.post("/api/auth/otp/verify", json={"mobile": "9000000001", "otp": r["demo_otp"]}).json()
    assert me["user"]["mobile"] == "9000000001" and me["next_step"] == "pan"
    # same Google account again -> same user
    c.cookies.clear()
    assert c.post("/api/auth/google", json={"credential": "x"}).json()["user"]["id"] == me["user"]["id"]


def test_apple_not_configured(tmp_path):
    _, c = make(tmp_path)
    assert c.post("/api/auth/apple", json={"id_token": "x"}).status_code == 501


def test_pan_prefill_defaults_and_editing(tmp_path):
    _, c = make(tmp_path)
    login(c)
    assert c.post("/api/me/pan", json={"pan": "ABCPS1234K", "consent": False}).status_code == 422
    assert c.post("/api/me/pan", json={"pan": "ABCCS1234K", "consent": True}).status_code == 422  # company PAN
    me = c.post("/api/me/pan", json={"pan": "abcps1234k", "consent": True}).json()
    p = me["profile"]
    assert p["name"].endswith("Sharma")                       # 5th letter of PAN = surname initial
    assert p["age"] and p["tax_regime"] == "NEW" and p["income_source"] == "credit bureau estimate"
    assert p["liabilities"] == sum(l["outstanding"] for l in me["bureau"]["loans"])
    assert me["kyc"]["pan_masked"] == "ABxxxxx34K"
    me = c.put("/api/me/profile", json={"annual_income": 3_000_000, "tax_regime": "OLD", "dependents": 0,
                                        "loans": [{"type": "Home loan", "outstanding": 500000}]}).json()
    assert me["profile"]["income_source"] == "you" and me["profile"]["slab_rate"] == 0.30
    assert me["profile"]["liabilities"] == 500000
    # A second account cannot claim the same PAN
    c.cookies.clear()
    login(c, "9123456789")
    assert c.post("/api/me/pan", json={"pan": "ABCPS1234K", "consent": True}).status_code == 409


def test_new_regime_slabs():
    assert slab_rate(1_000_000, "NEW") == 0.10
    assert slab_rate(2_475_000, "NEW") == 0.25
    assert slab_rate(3_000_000, "NEW") == 0.30
    assert slab_rate(900_000, "OLD") == 0.20


def test_locked_report_unlock_and_fee_due(tmp_path):
    _, c = make(tmp_path)
    assert onboard(c)["next_step"] == "done"
    r = c.get("/api/me/report").json()
    acc = r["access"]
    assert acc["locked"] and acc["quote"]["fee"] == min(round(acc["quote"]["savings_base"] * 0.20), 151000)
    # Locked: findings and value are visible, the actions are not.
    assert "holdings" not in r["switch_plan"] and r["switch_plan"]["annual_ter_saving"] > 0
    assert "timeline" not in r["insurance"]
    assert all("verdict" not in p and "headline" not in p for p in r["insurance"]["policies"])
    assert r["returns"]["xirr"] and r["portfolio"]["flags"]
    assert c.put("/api/me/actions/term-cover", json={"done": True}).status_code == 402
    assert c.post("/api/me/unlock", json={"accept": True, "terms_version": "old"}).status_code == 409
    assert c.post("/api/me/unlock", json={"accept": True, "terms_version": acc["quote"]["terms_version"]}).status_code == 200
    r = c.get("/api/me/report").json()
    assert not r["access"]["locked"] and r["access"]["agreement"]["status"] == "ACCEPTED"
    assert r["insurance"]["timeline"] and r["switch_plan"]["holdings"]
    keys = [a["key"] for a in r["plan"]["actions"]]
    assert keys[0] == "term-cover" and any(k.startswith("policy:") for k in keys) and any(k.startswith("switch:") for k in keys)
    for k in keys:
        out = c.put(f"/api/me/actions/{k}", json={"done": True}).json()
    assert out["done"] == out["total"] and out["fee_status"] == "DUE"
    assert c.put("/api/me/actions/nope", json={"done": True}).status_code == 404


def test_policy_enrichment_and_audit(tmp_path):
    _, c = make(tmp_path)
    onboard(c)
    c.post("/api/me/unlock", json={"accept": True, "terms_version": Settings(secret="x").fee_terms_version})
    labh = next(p for p in c.get("/api/me/report").json()["insurance"]["policies"] if p["plan_name"] == "LIC's Jeevan Labh")
    assert labh["surrender_value_is_estimate"]
    assert c.patch(f"/api/me/policies/{labh['policy_number']}",
                   json={"surrender_value": 210_000, "accrued_bonus": 150_000}).status_code == 200
    assert c.patch(f"/api/me/policies/{labh['policy_number']}", json={"product_code": "NOPE"}).status_code == 422
    assert c.patch("/api/me/policies/NOPE", json={"surrender_value": 1}).status_code == 404
    labh2 = next(p for p in c.get("/api/me/report").json()["insurance"]["policies"] if p["plan_name"] == "LIC's Jeevan Labh")
    assert labh2["surrender_value"] == 210_000 and not labh2["surrender_value_is_estimate"]
    events = [e["event"] for e in c.get("/api/me/audit").json()]
    assert events[:4] == ["user_registered", "signed_in", "pan_and_bureau_fetched", "profile_updated"]
    assert {"consent_requested", "fi_data_fetched", "fee_agreement_accepted", "policy_enriched"} <= set(events)


def test_data_survives_restart(tmp_path):
    _, c = make(tmp_path)
    onboard(c)
    cookie = c.cookies.get("so_session")
    _, c2 = make(tmp_path)                       # new process, same database
    c2.cookies.set("so_session", cookie)
    assert c2.get("/api/me").json()["next_step"] == "done"
    assert c2.get("/api/me/report").status_code == 200


def test_admin_endpoints_need_token(tmp_path):
    _, c = make(tmp_path, admin_token="t0k")
    me = onboard(c)
    uid = me["user"]["id"]
    assert c.post(f"/api/admin/users/{uid}/notes", json={"advisor": "A", "note": "n"}).status_code == 403
    assert c.post(f"/api/admin/users/{uid}/notes", json={"advisor": "A", "note": "n"},
                  headers={"x-admin-token": "t0k"}).status_code == 200
    assert c.get("/api/me/report").json()["advisor_notes"][0]["note"] == "n"


def test_rejected_consent_blocks_fetch(tmp_path):
    _, c = make(tmp_path)
    login(c)
    st = c.post("/api/me/consent").json()
    c.post(f"/aa-sim/approve?handle={st['handle']}&approve=false")
    assert c.post("/api/me/fetch").status_code == 409


def test_rahasya_style_decrypt_roundtrip():
    """Encrypt as an FIP/AA would, decrypt with the FIU routine."""
    fiu_priv, fip_priv = x25519.X25519PrivateKey.generate(), x25519.X25519PrivateKey.generate()
    fiu_nonce, fip_nonce = os.urandom(32), os.urandom(32)
    shared = fip_priv.exchange(fiu_priv.public_key())
    x = bytes(a ^ b for a, b in zip(fiu_nonce, fip_nonce))
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=x[:20], info=None).derive(shared)
    payload = json.dumps({"fiType": "MUTUAL_FUNDS"}).encode()
    ct = AESGCM(key).encrypt(x[-12:], base64.b64encode(payload), None)
    pub = fip_priv.public_key().public_bytes(serialization.Encoding.DER,
                                             serialization.PublicFormat.SubjectPublicKeyInfo)
    km = {"DHPublicKey": {"KeyValue": base64.b64encode(pub).decode()}, "Nonce": base64.b64encode(fip_nonce).decode()}
    out = decrypt_fi(fiu_priv, fiu_nonce, km, base64.b64encode(ct).decode())
    assert json.loads(out) == {"fiType": "MUTUAL_FUNDS"}
