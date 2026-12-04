"""Sign-in: mobile OTP, Google and Apple ID tokens, cookie sessions."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta
from functools import lru_cache

import jwt
from fastapi import HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import AuthSession, OtpCode, User, utcnow
from .settings import Settings

COOKIE = "so_session"
OTP_TTL = timedelta(minutes=5)
OTP_RESEND_AFTER = timedelta(seconds=30)
OTP_MAX_PER_HOUR = 5
OTP_MAX_ATTEMPTS = 5
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")

GOOGLE_JWKS = "https://www.googleapis.com/oauth2/v3/certs"
APPLE_JWKS = "https://appleid.apple.com/auth/keys"


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def clean_mobile(m: str) -> str:
    m = re.sub(r"\D", "", m or "")
    if len(m) == 12 and m.startswith("91"):
        m = m[2:]
    if not MOBILE_RE.match(m):
        raise HTTPException(422, "Enter a valid 10-digit Indian mobile number.")
    return m


# --- OTP ----------------------------------------------------------------------------------------
def issue_otp(db: Session, settings: Settings, mobile: str) -> tuple[str, int]:
    now = utcnow()
    last = db.scalars(select(OtpCode).where(OtpCode.mobile == mobile).order_by(OtpCode.id.desc())).first()
    if last and now - last.created_at < OTP_RESEND_AFTER:
        wait = int((OTP_RESEND_AFTER - (now - last.created_at)).total_seconds()) + 1
        raise HTTPException(429, f"Please wait {wait} seconds before asking for a new code.")
    sent = db.scalar(select(func.count()).select_from(OtpCode).where(
        OtpCode.mobile == mobile, OtpCode.created_at > now - timedelta(hours=1)))
    if sent >= OTP_MAX_PER_HOUR:
        raise HTTPException(429, "Too many codes requested. Try again in an hour.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(OtpCode(mobile=mobile, code_hash=settings.hmac(f"{mobile}:{code}", "otp"), expires_at=now + OTP_TTL))
    return code, int(OTP_RESEND_AFTER.total_seconds())


def check_otp(db: Session, settings: Settings, mobile: str, code: str) -> None:
    otp = db.scalars(select(OtpCode).where(OtpCode.mobile == mobile, OtpCode.used.is_(False))
                     .order_by(OtpCode.id.desc())).first()
    if not otp or otp.expires_at < utcnow():
        raise HTTPException(400, "This code has expired. Ask for a new one.")
    if otp.attempts >= OTP_MAX_ATTEMPTS:
        raise HTTPException(429, "Too many wrong attempts. Ask for a new code.")
    otp.attempts += 1
    if not secrets.compare_digest(otp.code_hash, settings.hmac(f"{mobile}:{(code or '').strip()}", "otp")):
        db.commit()
        raise HTTPException(400, "That code is not right. Please check and try again.")
    otp.used = True


# --- Google / Apple ID tokens -------------------------------------------------------------------
@lru_cache(maxsize=2)
def _jwks(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True)


def verify_google(token: str, client_id: str) -> dict:
    key = _jwks(GOOGLE_JWKS).get_signing_key_from_jwt(token).key
    claims = jwt.decode(token, key, algorithms=["RS256"], audience=client_id,
                        issuer=["accounts.google.com", "https://accounts.google.com"])
    if not claims.get("email_verified", False):
        raise HTTPException(401, "Your Google email is not verified.")
    return dict(sub=claims["sub"], email=claims.get("email"), name=claims.get("name"))


def verify_apple(token: str, client_id: str) -> dict:
    key = _jwks(APPLE_JWKS).get_signing_key_from_jwt(token).key
    claims = jwt.decode(token, key, algorithms=["RS256"], audience=client_id, issuer="https://appleid.apple.com")
    return dict(sub=claims["sub"], email=claims.get("email"), name=None)


# --- sessions -----------------------------------------------------------------------------------
def start_session(db: Session, settings: Settings, user: User, request: Request, response: Response) -> None:
    token = settings.new_token()
    db.add(AuthSession(token_hash=sha(token), user_id=user.id, expires_at=utcnow() + timedelta(days=settings.session_days),
                       user_agent=(request.headers.get("user-agent") or "")[:255]))
    user.last_login_at = utcnow()
    response.set_cookie(COOKIE, token, max_age=settings.session_days * 86400, httponly=True,
                        secure=settings.cookie_secure, samesite="lax", path="/")


def end_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        s = db.scalars(select(AuthSession).where(AuthSession.token_hash == sha(token))).first()
        if s:
            s.revoked = True
    response.delete_cookie(COOKIE, path="/")


def user_from_request(db: Session, request: Request) -> User | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    s = db.scalars(select(AuthSession).where(AuthSession.token_hash == sha(token))).first()
    if not s or s.revoked or s.expires_at < utcnow():
        return None
    return db.get(User, s.user_id)
