"""Production FIU client for a Sahamati-member Account Aggregator (ReBIT AA API v2).

STATUS: skeleton — request shapes follow the ReBIT NBFC-AA API spec; it must be
certified in the Sahamati sandbox before go-live. Many RIAs integrate through a
Technology Service Provider (TSP) instead; in that case implement `AAClient`
against the TSP's REST API and keep the rest of the app unchanged.

Before production:
  * Register as an FIU with each AA (or via TSP) and in the Sahamati Central Registry.
  * Obtain an access token from the Central Registry token service (token_provider).
  * Sign request bodies with a detached JWS (RS256) using the FIU's registered key.
  * Verify response JWS signatures with the AA's public key from the Central Registry.
  * Validate `decrypt_fi` against Sahamati 'Rahasya' test vectors.
  * Convert XML FI payloads (some FIPs send XML) to the JSON shape normalizer.py expects.
"""
from __future__ import annotations

import base64
import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .base import AAClient, ConsentRequest, ConsentStatus

API_VERSION = "2.0.0"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


@dataclass
class FIUConfig:
    fiu_id: str
    aa_base_url: str
    signing_key_pem: bytes             # FIU private key registered with Sahamati CR
    signing_key_id: str
    token_provider: Callable[[], str]  # returns a CR-issued bearer token
    timeout: float = 30.0


class ReBITAAClient(AAClient):
    def __init__(self, cfg: FIUConfig, http: httpx.Client | None = None):
        self.cfg = cfg
        self.http = http or httpx.Client(base_url=cfg.aa_base_url, timeout=cfg.timeout)
        self._key = serialization.load_pem_private_key(cfg.signing_key_pem, password=None)
        self._sessions: dict[str, x25519.X25519PrivateKey] = {}

    # ---- transport ------------------------------------------------------------
    def _jws(self, body: bytes) -> str:
        header = _b64url(json.dumps({"alg": "RS256", "kid": self.cfg.signing_key_id,
                                     "b64": False, "crit": ["b64"]}).encode())
        sig = self._key.sign(header.encode() + b"." + body, padding.PKCS1v15(), hashes.SHA256())
        return f"{header}..{_b64url(sig)}"   # detached payload

    def _post(self, path: str, payload: dict) -> dict:
        body = json.dumps(payload, separators=(",", ":")).encode()
        r = self.http.post(path, content=body, headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.cfg.token_provider()}",
            "x-jws-signature": self._jws(body),
        })
        r.raise_for_status()
        # TODO: verify r.headers["x-jws-signature"] with the AA's CR-published key.
        return r.json()

    def _envelope(self) -> dict:
        return {"ver": API_VERSION, "timestamp": _now(), "txnid": str(uuid.uuid4())}

    # ---- consent ----------------------------------------------------------------
    def create_consent(self, req: ConsentRequest) -> ConsentStatus:
        start = datetime.now(timezone.utc)
        payload = {**self._envelope(), "ConsentDetail": {
            "consentStart": start.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "consentExpiry": (start + timedelta(days=365 * req.consent_expiry_years)).isoformat(
                timespec="milliseconds").replace("+00:00", "Z"),
            "consentMode": req.consent_mode,
            "fetchType": req.fetch_type,
            "consentTypes": ["PROFILE", "SUMMARY", "TRANSACTIONS"],
            "fiTypes": req.fi_types,
            "DataConsumer": {"id": self.cfg.fiu_id, "type": "FIU"},
            "Customer": {"id": req.customer_vua},
            "Purpose": {"code": req.purpose_code, "refUri": "https://api.rebit.org.in/aa/purpose/101.xml",
                        "text": req.purpose_text, "Category": {"type": "string"}},
            "FIDataRange": {"from": f"{req.data_from.isoformat()}T00:00:00.000Z", "to": _now()},
            "DataLife": {"unit": "YEAR", "value": req.data_life_years},
            "Frequency": {"unit": req.frequency.split("/")[1], "value": int(req.frequency.split("/")[0])},
        }}
        res = self._post("/Consent", payload)
        return ConsentStatus(handle=res["ConsentHandle"], status="PENDING")

    def consent_status(self, handle: str) -> ConsentStatus:
        res = self._post("/Consent/handle", {**self._envelope(), "ConsentHandle": handle})
        cs = res.get("ConsentStatus", {})
        return ConsentStatus(handle=handle, status=cs.get("status", "PENDING"), consent_id=cs.get("id"))

    # ---- FI data ------------------------------------------------------------------
    def fetch(self, consent_id: str) -> list[dict]:
        priv = x25519.X25519PrivateKey.generate()
        nonce = os.urandom(32)
        pub = priv.public_key().public_bytes(serialization.Encoding.DER,
                                             serialization.PublicFormat.SubjectPublicKeyInfo)
        req = {**self._envelope(),
               "FIDataRange": {"from": "2000-01-01T00:00:00.000Z", "to": _now()},
               "Consent": {"id": consent_id},
               "KeyMaterial": {"cryptoAlg": "ECDH", "curve": "Curve25519", "params": "",
                               "DHPublicKey": {"expiry": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
                                               "Parameters": "", "KeyValue": base64.b64encode(pub).decode()},
                               "Nonce": base64.b64encode(nonce).decode()}}
        session_id = self._post("/FI/request", req)["sessionId"]
        # In production, wait for the AA's FI-ready notification (FIU /FI/Notification)
        # rather than calling fetch immediately.
        res = self._post("/FI/fetch", {**self._envelope(), "sessionId": session_id})
        out = []
        for fip in res.get("FI", []):
            km = fip["KeyMaterial"]
            for d in fip.get("data", []):
                out.append(json.loads(decrypt_fi(priv, nonce, km, d["encryptedFI"])))
        return out


def _load_peer_key(key_value: str) -> x25519.X25519PublicKey:
    if "BEGIN PUBLIC KEY" in key_value:
        return serialization.load_pem_public_key(key_value.encode())
    raw = base64.b64decode(key_value)
    if len(raw) == 32:
        return x25519.X25519PublicKey.from_public_bytes(raw)
    return serialization.load_der_public_key(raw)


def decrypt_fi(our_priv: x25519.X25519PrivateKey, our_nonce: bytes, their_km: dict,
               encrypted_b64: str) -> str:
    """ECDH(Curve25519) + HKDF-SHA256 + AES-256-GCM, per the Sahamati 'Rahasya' scheme:
    salt = (nonceA XOR nonceB)[:20], iv = (nonceA XOR nonceB)[-12:]."""
    shared = our_priv.exchange(_load_peer_key(their_km["DHPublicKey"]["KeyValue"]))
    their_nonce = base64.b64decode(their_km["Nonce"])
    xored = bytes(a ^ b for a, b in zip(our_nonce, their_nonce))
    salt, iv = xored[:20], xored[-12:]
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=None).derive(shared)
    plain = AESGCM(key).decrypt(iv, base64.b64decode(encrypted_b64), None)
    try:
        return base64.b64decode(plain, validate=True).decode()
    except Exception:
        return plain.decode()
