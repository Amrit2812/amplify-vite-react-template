import base64
import json
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi.testclient import TestClient

from app.aa.rebit_client import decrypt_fi
from app.audit import AuditLog
from app.main import create_app


def test_full_flow(tmp_path):
    app = create_app(audit=AuditLog(tmp_path / "a.db"))
    c = TestClient(app)
    cid = c.post("/api/clients", json={"name": "T", "liabilities": 4_000_000}).json()["client_id"]
    assert c.post(f"/api/clients/{cid}/fetch").status_code == 409            # no consent yet
    st = c.post(f"/api/clients/{cid}/consent", json={"vua": "999@aa"}).json()
    assert st["status"] == "PENDING"
    c.post(f"/aa-sim/approve?handle={st['handle']}&approve=true")
    assert c.get(f"/api/clients/{cid}/consent").json()["status"] == "ACTIVE"
    f = c.post(f"/api/clients/{cid}/fetch").json()
    assert f["mutual_fund_holdings"] == 7 and f["insurance_policies"] == 7
    r = c.get(f"/api/clients/{cid}/report?as_of=2026-12-03").json()
    assert {"portfolio", "switch_plan", "insurance", "disclaimer"} <= r.keys()
    labh = next(p for p in r["insurance"]["policies"] if p["plan_name"] == "LIC's Jeevan Labh")
    assert labh["surrender_value_is_estimate"]
    # Client adds the insurer's surrender quote and vested bonus -> analysis uses them.
    assert c.patch(f"/api/clients/{cid}/policies/{labh['policy_number']}",
                   json={"surrender_value": 210_000, "accrued_bonus": 150_000}).status_code == 200
    assert c.patch(f"/api/clients/{cid}/policies/{labh['policy_number']}",
                   json={"product_code": "NOPE"}).status_code == 422
    r2 = c.get(f"/api/clients/{cid}/report?as_of=2026-12-03").json()
    labh2 = next(p for p in r2["insurance"]["policies"] if p["plan_name"] == "LIC's Jeevan Labh")
    assert labh2["surrender_value"] == 210_000 and not labh2["surrender_value_is_estimate"]
    assert c.get("/api/insurance/products").json()["products"]
    events = [e["event"] for e in c.get(f"/api/clients/{cid}/audit").json()]
    assert events == ["client_created", "consent_requested", "fi_data_fetched", "report_generated",
                      "policy_enriched", "report_generated"]


def test_rejected_consent_blocks_fetch(tmp_path):
    c = TestClient(create_app(audit=AuditLog(tmp_path / "a.db")))
    cid = c.post("/api/clients", json={}).json()["client_id"]
    st = c.post(f"/api/clients/{cid}/consent", json={"vua": "x@aa"}).json()
    c.post(f"/aa-sim/approve?handle={st['handle']}&approve=false")
    assert c.post(f"/api/clients/{cid}/fetch").status_code == 409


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
