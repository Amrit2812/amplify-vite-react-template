"""In-memory AA simulator: consent -> customer approves on AA app -> FI fetch."""
from __future__ import annotations

import uuid

from . import mock_data
from .base import AAClient, ConsentRequest, ConsentStatus


class MockAAClient(AAClient):
    def __init__(self) -> None:
        self._consents: dict[str, dict] = {}

    def create_consent(self, req: ConsentRequest) -> ConsentStatus:
        handle = str(uuid.uuid4())
        self._consents[handle] = dict(req=req, status="PENDING", consent_id=None)
        return ConsentStatus(handle=handle, status="PENDING",
                             redirect_url=f"/aa-sim/approve?handle={handle}")

    def approve(self, handle: str, approve: bool = True) -> ConsentStatus:
        """Simulates the customer acting on the consent in their AA app."""
        c = self._consents[handle]
        c["status"] = "ACTIVE" if approve else "REJECTED"
        if approve:
            c["consent_id"] = str(uuid.uuid4())
        return self.consent_status(handle)

    def consent_status(self, handle: str) -> ConsentStatus:
        c = self._consents[handle]
        return ConsentStatus(handle=handle, status=c["status"], consent_id=c["consent_id"])

    def fetch(self, consent_id: str) -> list[dict]:
        match = [c for c in self._consents.values() if c["consent_id"] == consent_id]
        if not match or match[0]["status"] != "ACTIVE":
            raise PermissionError("Consent not active")
        types = set(match[0]["req"].fi_types)
        return [a for a in mock_data.all_fi_data() if a["fiType"] in types]
