"""Runtime settings from environment variables (see README, 'Configuration')."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import warnings
from dataclasses import dataclass, field

from cryptography.fernet import Fernet


def _env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


@dataclass
class Settings:
    app_env: str = field(default_factory=lambda: _env("APP_ENV", "development"))
    # Demo mode: no real SMS / PAN / bureau provider; OTP is shown on screen. Never for real clients.
    demo_mode: bool = field(default_factory=lambda: _env("DEMO_MODE", "true").lower() == "true")
    secret: str = field(default_factory=lambda: _env("APP_SECRET", ""))
    cookie_secure: bool = field(default_factory=lambda: _env("COOKIE_SECURE", "false").lower() == "true")
    session_days: int = field(default_factory=lambda: int(_env("SESSION_DAYS", "30")))
    sms_provider: str | None = field(default_factory=lambda: _env("SMS_PROVIDER"))          # "msg91"
    msg91_auth_key: str | None = field(default_factory=lambda: _env("MSG91_AUTH_KEY"))
    msg91_template_id: str | None = field(default_factory=lambda: _env("MSG91_TEMPLATE_ID"))
    google_client_id: str | None = field(default_factory=lambda: _env("GOOGLE_CLIENT_ID"))
    apple_client_id: str | None = field(default_factory=lambda: _env("APPLE_CLIENT_ID"))     # Services ID
    apple_redirect_uri: str | None = field(default_factory=lambda: _env("APPLE_REDIRECT_URI"))
    pan_provider: str = field(default_factory=lambda: _env("PAN_PROVIDER", "mock"))
    bureau_provider: str = field(default_factory=lambda: _env("BUREAU_PROVIDER", "mock"))
    fee_pct: float = field(default_factory=lambda: float(_env("FEE_PCT", "0.20")))
    # SEBI IA fixed-fee mode limit per family per year (Master Circular 27-Jun-2025). 0 = no cap.
    fee_cap: float = field(default_factory=lambda: float(_env("FEE_CAP", "151000")))
    fee_terms_version: str = field(default_factory=lambda: _env("FEE_TERMS_VERSION", "2026-12-v1"))
    admin_token: str | None = field(default_factory=lambda: _env("ADMIN_TOKEN"))
    ria_name: str = field(default_factory=lambda: _env("RIA_NAME", "Your RIA Firm"))
    ria_reg_no: str = field(default_factory=lambda: _env("RIA_REG_NO", "INA000000000"))

    def __post_init__(self) -> None:
        if not self.secret:
            if self.app_env == "production":
                raise RuntimeError("APP_SECRET must be set in production")
            warnings.warn("APP_SECRET not set — using an insecure development secret.")
            self.secret = "dev-only-insecure-secret-change-me"
        if self.app_env == "production" and self.demo_mode and not os.environ.get("ALLOW_DEMO_IN_PRODUCTION"):
            warnings.warn("DEMO_MODE is on: OTPs are shown on screen and PAN/bureau data is simulated.")

    # --- crypto helpers -------------------------------------------------------------------------
    def _key(self, purpose: str) -> bytes:
        return hashlib.sha256(f"{purpose}:{self.secret}".encode()).digest()

    def hmac(self, value: str, purpose: str = "lookup") -> str:
        return hmac.new(self._key(purpose), value.encode(), hashlib.sha256).hexdigest()

    @property
    def fernet(self) -> Fernet:
        return Fernet(base64.urlsafe_b64encode(self._key("fernet")))

    def encrypt(self, value: str) -> str:
        return self.fernet.encrypt(value.encode()).decode()

    def decrypt(self, token: str) -> str:
        return self.fernet.decrypt(token.encode()).decode()

    @staticmethod
    def new_token() -> str:
        return secrets.token_urlsafe(32)
