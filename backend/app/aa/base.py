"""Account Aggregator client interface used by the app (the RIA acts as the FIU)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date

FI_TYPES = ["MUTUAL_FUNDS", "INSURANCE_POLICIES"]


@dataclass
class ConsentRequest:
    customer_vua: str                       # e.g. 9876543210@onemoney
    fi_types: list[str] = field(default_factory=lambda: list(FI_TYPES))
    purpose_code: str = "101"               # Wealth management service (ReBIT purpose codes)
    purpose_text: str = "Portfolio review and investment advice by SEBI-registered RIA"
    consent_mode: str = "STORE"             # RIA must retain records (SEBI RIA Regs: 5 years)
    fetch_type: str = "PERIODIC"
    frequency: str = "1/MONTH"
    data_from: date = date(2000, 1, 1)      # full history needed for FIFO cost basis
    data_life_years: int = 5
    consent_expiry_years: int = 1


@dataclass
class ConsentStatus:
    handle: str
    status: str                             # PENDING / ACTIVE / REJECTED / REVOKED / PAUSED / EXPIRED
    consent_id: str | None = None
    redirect_url: str | None = None


class AAClient(ABC):
    @abstractmethod
    def create_consent(self, req: ConsentRequest) -> ConsentStatus: ...

    @abstractmethod
    def consent_status(self, handle: str) -> ConsentStatus: ...

    @abstractmethod
    def fetch(self, consent_id: str) -> list[dict]:
        """Run an FI data session and return decrypted FI payloads (one dict per account)."""
