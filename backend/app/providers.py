"""External identity / data providers behind small interfaces, so real vendors can be swapped in.

SMS OTP       MSG91 (India DLT-registered template) — or the demo provider that shows the code on screen.
PAN details   A KYC API (e.g. Protean/NSDL via a licensed KYC vendor) returning name and date of birth.
Credit bureau A consented bureau pull (TransUnion CIBIL / Experian / CRIF) via a licensed partner,
              returning open loans and an income estimate.
Only the demo (mock) PAN and bureau providers are implemented: real ones need a signed vendor contract.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date

import httpx

from .settings import Settings

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


class ProviderError(Exception):
    pass


# --- SMS ----------------------------------------------------------------------------------------
class SmsSender:
    shows_code_on_screen = False

    def send_otp(self, mobile: str, code: str) -> None:
        raise NotImplementedError


class DemoSms(SmsSender):
    shows_code_on_screen = True

    def send_otp(self, mobile: str, code: str) -> None:
        return None


class Msg91Sms(SmsSender):
    """MSG91 OTP API v5. Needs a DLT-approved OTP template in MSG91 (TRAI rules)."""

    def __init__(self, auth_key: str, template_id: str):
        self.auth_key, self.template_id = auth_key, template_id

    def send_otp(self, mobile: str, code: str) -> None:
        r = httpx.post("https://control.msg91.com/api/v5/otp",
                       params={"template_id": self.template_id, "mobile": f"91{mobile}", "otp": code},
                       headers={"authkey": self.auth_key}, timeout=10)
        if r.status_code >= 400 or r.json().get("type") == "error":
            raise ProviderError("Could not send the SMS. Please try again.")


def sms_sender(s: Settings) -> SmsSender:
    if s.sms_provider == "msg91" and s.msg91_auth_key and s.msg91_template_id:
        return Msg91Sms(s.msg91_auth_key, s.msg91_template_id)
    if s.demo_mode:
        return DemoSms()
    raise RuntimeError("No SMS provider configured (set SMS_PROVIDER=msg91 or DEMO_MODE=true)")


# --- PAN ----------------------------------------------------------------------------------------
FIRST = ["Asha", "Rohan", "Priya", "Vikram", "Neha", "Arjun", "Kavya", "Rahul", "Meera", "Siddharth",
         "Ananya", "Karan", "Isha", "Aditya", "Pooja", "Nikhil"]
SURNAMES = {c: n for c, n in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
            ["Agarwal", "Bansal", "Chopra", "Desai", "Eapen", "Fernandes", "Gupta", "Hegde", "Iyer", "Joshi",
             "Kapoor", "Lal", "Mehta", "Nair", "Oberoi", "Patel", "Qureshi", "Reddy", "Sharma", "Thakur",
             "Upadhyay", "Verma", "Wadhwa", "Xavier", "Yadav", "Zaveri"])}


def _h(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest(), 16)


def validate_pan(pan: str) -> str:
    pan = (pan or "").strip().upper()
    if not PAN_RE.match(pan):
        raise ProviderError("That doesn't look like a PAN. It has 10 characters, like ABCPS1234K.")
    if pan[3] != "P":
        raise ProviderError("Please use an individual's PAN (the 4th letter is P).")
    return pan


class PanProvider:
    def fetch(self, pan: str) -> dict:
        raise NotImplementedError


class DemoPan(PanProvider):
    """Deterministic simulated PAN lookup. Surname starts with the PAN's 5th letter, as real PANs do."""

    def fetch(self, pan: str) -> dict:
        h = _h(pan, "pan")
        dob = date(1972 + h % 26, 1 + (h >> 8) % 12, 1 + (h >> 16) % 28)
        return dict(name=f"{FIRST[(h >> 24) % len(FIRST)]} {SURNAMES[pan[4]]}", dob=dob.isoformat(),
                    pan_status="VALID", aadhaar_linked=True, source="demo")


def pan_provider(s: Settings) -> PanProvider:
    if s.pan_provider == "mock":
        return DemoPan()
    raise RuntimeError(f"PAN provider '{s.pan_provider}' not implemented — add it in providers.py")


# --- Credit bureau ------------------------------------------------------------------------------
class BureauProvider:
    def fetch(self, pan: str, name: str, dob: str, mobile: str | None) -> dict:
        raise NotImplementedError


class DemoBureau(BureauProvider):
    def fetch(self, pan: str, name: str, dob: str, mobile: str | None) -> dict:
        h = _h(pan, "bureau")
        income = 1_200_000 + (h % 40) * 100_000                       # ₹12 L – ₹51 L
        loans = []
        if h % 3:
            loans.append(dict(type="Home loan", lender="Demo Bank", outstanding=round(income * (1.2 + (h >> 6) % 20 / 10), -4),
                              emi=round(income * 0.022, -2)))
        if (h >> 3) % 2:
            loans.append(dict(type="Car loan", lender="Demo Finance", outstanding=round(300_000 + (h >> 9) % 6 * 100_000, -4),
                              emi=round(12_000 + (h >> 9) % 6 * 2_500, -2)))
        loans.append(dict(type="Credit card", lender="Demo Card", outstanding=round(20_000 + (h >> 12) % 8 * 10_000, -3), emi=0))
        return dict(score=680 + (h >> 20) % 170, income_estimate=income, loans=loans,
                    fetched_on=date.today().isoformat(), source="demo")


def bureau_provider(s: Settings) -> BureauProvider:
    if s.bureau_provider == "mock":
        return DemoBureau()
    raise RuntimeError(f"Bureau provider '{s.bureau_provider}' not implemented — add it in providers.py")
