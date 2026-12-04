"""Persistence: SQLAlchemy 2.0. SQLite by default, Postgres in production via DATABASE_URL.

Tables
  users            one row per person (mobile and/or Google / Apple identity)
  auth_sessions    login sessions (only a SHA-256 of the cookie token is stored)
  otp_codes        one-time passwords (hashed, expiring, attempt-limited)
  clients          the advisory file: profile, PAN/bureau results, AA consent, fetched FI data
  fee_agreements   the client's acceptance of the success fee (amount frozen at acceptance)
  action_status    which plan steps the client has executed
  audit_events     append-only log (SEBI RIA record keeping: 5 years)
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
                        create_engine, select)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mobile: Mapped[str | None] = mapped_column(String(15), unique=True, index=True)
    mobile_verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    email: Mapped[str | None] = mapped_column(String(255), index=True)
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    apple_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="client")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    user_agent: Mapped[str | None] = mapped_column(String(255))


class OtpCode(Base):
    __tablename__ = "otp_codes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mobile: Mapped[str] = mapped_column(String(15), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class Client(Base):
    __tablename__ = "clients"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    profile: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)     # editable inputs
    pan_hash: Mapped[str | None] = mapped_column(String(64), index=True)   # HMAC, for de-duplication
    pan_enc: Mapped[str | None] = mapped_column(Text)                      # Fernet-encrypted PAN
    pan_masked: Mapped[str | None] = mapped_column(String(10))
    kyc: Mapped[dict[str, Any] | None] = mapped_column(JSON)               # PAN-fetch result
    bureau: Mapped[dict[str, Any] | None] = mapped_column(JSON)            # credit-bureau result
    consent: Mapped[dict[str, Any] | None] = mapped_column(JSON)           # AA consent status
    fi_raw: Mapped[list[Any] | None] = mapped_column(JSON)                 # decrypted FI payloads
    fi_fetched_at: Mapped[datetime | None] = mapped_column(DateTime)
    policy_updates: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notes: Mapped[list[Any]] = mapped_column(JSON, default=list)
    prefs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class FeeAgreement(Base):
    __tablename__ = "fee_agreements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    savings_base: Mapped[float] = mapped_column(Float)
    fee_pct: Mapped[float] = mapped_column(Float)
    fee_cap: Mapped[float | None] = mapped_column(Float)
    fee_amount: Mapped[float] = mapped_column(Float)
    terms_version: Mapped[str] = mapped_column(String(20))
    accepted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    accepted_ip: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="ACCEPTED")   # ACCEPTED / DUE / PAID / WAIVED
    due_at: Mapped[datetime | None] = mapped_column(DateTime)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    payment_ref: Mapped[str | None] = mapped_column(String(100))


class ActionStatus(Base):
    __tablename__ = "action_status"
    __table_args__ = (UniqueConstraint("client_id", "action_key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    action_key: Mapped[str] = mapped_column(String(120))
    done_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    actor: Mapped[str] = mapped_column(String(100), default="client")
    event: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


def _jsonable(o: Any) -> Any:
    return json.loads(json.dumps(o, default=lambda x: x.isoformat() if isinstance(x, (date, datetime)) else str(x)))


class Database:
    def __init__(self, url: str | None = None):
        url = url or os.environ.get("DATABASE_URL") or "sqlite:///./secondopinion.db"
        if url.startswith("postgres://"):            # Render / Heroku style URL
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, connect_args=args, pool_pre_ping=True)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(self.engine, expire_on_commit=False)

    def session(self) -> Session:
        return self.Session()

    def audit(self, s: Session, user_id: int | None, event: str, payload: dict | None = None,
              actor: str = "client") -> None:
        s.add(AuditEvent(user_id=user_id, event=event, payload=_jsonable(payload or {}), actor=actor))

    def history(self, s: Session, user_id: int) -> list[dict]:
        rows = s.scalars(select(AuditEvent).where(AuditEvent.user_id == user_id).order_by(AuditEvent.id))
        return [dict(ts=r.ts.isoformat(timespec="seconds"), actor=r.actor, event=r.event, payload=r.payload)
                for r in rows]
