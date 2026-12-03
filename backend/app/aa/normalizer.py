"""Map decrypted ReBIT FI payloads (MUTUAL_FUNDS, INSURANCE_POLICIES) to domain models.

Field names follow the ReBIT FI schemas in JSON form. AA/TSP implementations differ
slightly (camelCase vs attributes, nesting), so keep every mapping in this module.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from ..engine.lots import build_lots
from ..models import Benefit, Holding, Policy, PolicyType, Scheme, Transaction

DATA = Path(__file__).resolve().parent.parent / "data"


def load_scheme_master(path: Path | None = None) -> dict[str, Scheme]:
    raw = json.loads((path or DATA / "scheme_master.json").read_text())
    return {s["isin"]: Scheme(**s) for s in raw["schemes"]}


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s[:10]) if s else None


def _detect_sip(txns: list[Transaction], as_of: date) -> tuple[bool, float]:
    buys = sorted((t for t in txns if t.txn_type in ("SIP", "BUY")), key=lambda t: t.txn_date)
    recent = [t for t in buys if (as_of - t.txn_date).days <= 100]
    if len(recent) >= 3:
        amts = [t.amount for t in recent[-3:]]
        if max(amts) - min(amts) <= 0.05 * max(amts):
            return True, amts[-1]
    return False, 0.0


def normalise_mutual_funds(accounts: list[dict], schemes: dict[str, Scheme],
                           as_of: date) -> tuple[list[Holding], list[str]]:
    holdings, warnings = [], []
    for acc in accounts:
        txns_raw = acc.get("transactions", {}).get("transaction", [])
        for h in acc["summary"]["investment"]["holdings"]["holding"]:
            isin = h["isin"]
            scheme = schemes.get(isin)
            if scheme is None:
                warnings.append(f"ISIN {isin} (folio {h.get('folioNo')}) not in scheme master — skipped.")
                continue
            txns = [Transaction(txn_date=_d(t["transactionDate"]), txn_type=t["txnType"].upper(),
                                units=float(t["units"]), nav=float(t["nav"]), amount=float(t["amount"]))
                    for t in txns_raw if t.get("isin", isin) == isin]
            hold = Holding(folio=h["folioNo"], isin=isin, scheme=scheme,
                           units=float(h["closingUnits"]), nav=float(h["nav"]),
                           nav_date=_d(h["navDate"]), transactions=txns)
            if float(h.get("lienUnits") or 0) > 0:
                warnings.append(f"{scheme.name}: {h['lienUnits']} units under lien cannot be switched.")
            hold.lots, w = build_lots(hold)
            warnings.extend(w)
            hold.sip_active, hold.sip_amount = _detect_sip(txns, as_of)
            holdings.append(hold)
    return holdings, warnings


def normalise_insurance(accounts: list[dict], as_of: date) -> tuple[list[Policy], list[str]]:
    out, warnings = [], []
    for acc in accounts:
        s = acc["summary"]
        try:
            ptype = PolicyType(s["policyType"].upper())
        except ValueError:
            warnings.append(f"Policy {s.get('policyNumber')}: unknown type {s.get('policyType')} — skipped.")
            continue
        freq = (s.get("premiumFrequency") or "YEARLY").upper()
        mult = {"YEARLY": 1, "ANNUAL": 1, "HALF_YEARLY": 2, "QUARTERLY": 4, "MONTHLY": 12}.get(freq, 1)
        benefits = [Benefit(due_date=_d(b["dueDate"]), amount=float(b["amount"]), label=b.get("label", ""))
                    for b in acc.get("x-benefitIllustration", [])]
        sv = s.get("surrenderValue")
        out.append(Policy(
            policy_number=s["policyNumber"], insurer=s.get("insurer", ""), plan_name=s.get("policyName", ""),
            policy_type=ptype, start_date=_d(s["policyStartDate"]), maturity_date=_d(s["policyMaturityDate"]),
            premium_paying_term_years=int(s["premiumPaymentYears"]),
            annual_premium=float(s["premiumAmount"]) * mult, sum_assured=float(s["sumAssured"]),
            premiums_paid=int(s.get("premiumsPaid", 0)), next_premium_date=_d(s.get("nextPremiumDueDate")),
            accrued_bonus=float(s.get("bonusAccrued") or 0), future_benefits=benefits,
            plan_number=s.get("planNumber"), uin=s.get("uin"),
            survival_benefits_paid=float(s.get("survivalBenefitsPaid") or 0),
            surrender_value=float(sv) if sv is not None else None,
            fund_value=float(s["fundValue"]) if s.get("fundValue") is not None else None,
            annual_charges_pct=s.get("annualChargesPct"), riders=s.get("riders", []),
        ))
    return out, warnings


def normalise(fi_data: list[dict], schemes: dict[str, Scheme], as_of: date) -> dict:
    mf = [a for a in fi_data if a.get("fiType") == "MUTUAL_FUNDS"]
    ins = [a for a in fi_data if a.get("fiType") == "INSURANCE_POLICIES"]
    holdings, w1 = normalise_mutual_funds(mf, schemes, as_of)
    policies, w2 = normalise_insurance(ins, as_of)
    return dict(holdings=holdings, policies=policies, warnings=w1 + w2)
