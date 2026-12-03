"""Deterministic demo FI data shaped like ReBIT MUTUAL_FUNDS / INSURANCE_POLICIES payloads
(JSON flavour, after decryption). Used by the mock AA client and tests."""
from __future__ import annotations

import math
from datetime import date

from ..engine.finance import add_months, years_between

NAV_DATE = date(2026, 12, 2)

# isin -> (nav on NAV_DATE, cagr used to back-fill historical NAVs)
NAV_MODEL = {
    "INFALP01R018": (118.40, 0.115),
    "INFBCN03R010": (92.50, 0.19),
    "INFCRS04R017": (145.00, 0.16),
    "INFEVR02R014": (112.00, 0.10),
    "INFFLC05R013": (38.20, 0.07),
    "INFGRN06R019": (21.80, 0.15),
    "INFHRZ07D015": (265.00, 0.14),
}


def nav_on(isin: str, d: date) -> float:
    now, cagr = NAV_MODEL[isin]
    base = now / (1 + cagr) ** years_between(d, NAV_DATE)
    return round(base * (1 + 0.04 * math.sin(d.toordinal() / 97)), 4)


def _txn(i: int, isin: str, d: date, amount: float, kind: str = "BUY", nav: float | None = None) -> dict:
    nav = nav or nav_on(isin, d)
    return {"txnId": f"T{i:06d}", "isin": isin, "txnType": kind, "mode": "PHYSICAL",
            "transactionDate": d.isoformat(), "nav": nav, "units": round(amount / nav, 3),
            "amount": round(amount, 2), "narration": "SIP Purchase" if kind == "SIP" else kind.title()}


def _sip(start: date, end: date, amount: float, isin: str, seq: list[int]) -> list[dict]:
    out, d = [], start
    while d <= end:
        seq[0] += 1
        out.append(_txn(seq[0], isin, d, amount, "SIP"))
        d = add_months(d, 1)
    return out


def _mf_account(folio: str, isin: str, amc: str, txns: list[dict]) -> dict:
    units = 0.0
    for t in txns:
        units += t["units"] if t["txnType"] in ("BUY", "SIP") else -t["units"]
    nav = NAV_MODEL[isin][0]
    return {
        "fiType": "MUTUAL_FUNDS",
        "linkedAccRef": f"LAR-{folio}",
        "maskedFolioNo": "XXXX" + folio[-4:],
        "profile": {"holders": {"holder": [{"name": "Demo Client", "pan": "XXXXX1234X", "mobile": "XXXXXX3210"}]}},
        "summary": {"investment": {"holdings": {"holding": [{
            "amc": amc, "registrar": "CAMS" if int(folio[-1]) % 2 else "KFINTECH", "isin": isin,
            "folioNo": folio, "closingUnits": round(units, 3), "lienUnits": 0,
            "nav": nav, "navDate": NAV_DATE.isoformat(), "lockingUnits": 0}]}}},
        "transactions": {"startDate": txns[0]["transactionDate"], "endDate": NAV_DATE.isoformat(),
                         "transaction": txns},
    }


def mutual_funds() -> list[dict]:
    seq = [0]

    def nxt() -> int:
        seq[0] += 1
        return seq[0]

    accts = []
    a = "INFALP01R018"
    redeem_d = date(2023, 7, 5)
    accts.append(_mf_account("10234567/89", a, "Alpha Mutual Fund", [
        _txn(nxt(), a, date(2016, 6, 15), 300_000),
        _txn(nxt(), a, date(2021, 3, 10), 200_000),
        _txn(nxt(), a, redeem_d, 100_000, "SELL"),
    ]))
    b = "INFBCN03R010"
    accts.append(_mf_account("55501234", b, "Beacon Mutual Fund",
                             _sip(date(2023, 1, 5), date(2026, 11, 5), 15_000, b, seq)))
    c = "INFCRS04R017"
    accts.append(_mf_account("77712345/01", c, "Crest Mutual Fund",
                             _sip(date(2022, 4, 10), date(2026, 11, 10), 12_500, c, seq)))
    e = "INFEVR02R014"
    accts.append(_mf_account("30098765", e, "Everest Mutual Fund", [
        _txn(nxt(), e, date(2024, 9, 26), 400_000, nav=118.0)]))
    f = "INFFLC05R013"
    accts.append(_mf_account("4401122/33", f, "Falcon Mutual Fund", [
        _txn(nxt(), f, date(2022, 6, 20), 300_000),
        _txn(nxt(), f, date(2024, 1, 15), 200_000)]))
    g = "INFGRN06R019"
    accts.append(_mf_account("90011223", g, "Granite Mutual Fund", [
        _txn(nxt(), g, date(2025, 8, 18), 500_000)]))
    h = "INFHRZ07D015"
    accts.append(_mf_account("12121212", h, "Horizon Mutual Fund",
                             _sip(date(2024, 4, 1), date(2026, 11, 1), 10_000, h, seq)))
    return accts


def _policy(**s) -> dict:
    illustration = s.pop("benefitIllustration", [])
    return {
        "fiType": "INSURANCE_POLICIES",
        "linkedAccRef": "LAR-" + s["policyNumber"],
        "maskedPolicyNumber": "XXXX" + s["policyNumber"][-4:],
        "profile": {"holders": {"holder": [{"name": "Demo Client", "pan": "XXXXX1234X"}]}},
        "summary": s,
        # Not part of the ReBIT schema: projected benefits come from the insurer's
        # benefit illustration, uploaded by the RIA or fetched from the insurer.
        "x-benefitIllustration": illustration,
    }


def insurance() -> list[dict]:
    """A typical household: four LIC savings plans bought over the years, one private
    guaranteed-income plan, a ULIP and a term plan. Premiums are representative."""
    return [
        _policy(policyNumber="LIC812345678", insurer="Life Insurance Corporation of India",
                policyName="LIC's New Endowment Plan", planNumber="814", policyType="ENDOWMENT",
                policyStartDate="2016-08-10", policyMaturityDate="2036-08-10", premiumPaymentYears=20,
                premiumAmount=14_900, premiumFrequency="YEARLY", premiumsPaid=11,
                nextPremiumDueDate="2027-08-10", sumAssured=300_000),
        _policy(policyNumber="LIC836002211", insurer="Life Insurance Corporation of India",
                policyName="LIC's Jeevan Labh", planNumber="836", policyType="ENDOWMENT",
                policyStartDate="2019-03-28", policyMaturityDate="2040-03-28", premiumPaymentYears=15,
                premiumAmount=28_100, premiumFrequency="YEARLY", premiumsPaid=8,
                nextPremiumDueDate="2027-03-28", sumAssured=500_000, riders=["Accident Benefit"]),
        _policy(policyNumber="LIC920774410", insurer="Life Insurance Corporation of India",
                policyName="LIC's New Money Back Plan - 20 years", planNumber="920", policyType="MONEY_BACK",
                policyStartDate="2021-06-15", policyMaturityDate="2041-06-15", premiumPaymentYears=15,
                premiumAmount=12_700, premiumFrequency="YEARLY", premiumsPaid=6,
                nextPremiumDueDate="2027-06-15", sumAssured=200_000, survivalBenefitsPaid=40_000),
        _policy(policyNumber="LIC915330098", insurer="Life Insurance Corporation of India",
                policyName="LIC's New Jeevan Anand", planNumber="915", policyType="ENDOWMENT",
                policyStartDate="2023-02-05", policyMaturityDate="2048-02-05", premiumPaymentYears=25,
                premiumAmount=20_300, premiumFrequency="YEARLY", premiumsPaid=4,
                nextPremiumDueDate="2027-02-05", sumAssured=500_000),
        _policy(policyNumber="SL0022900417", insurer="Sunrise Life Insurance",
                policyName="Guaranteed Income Plan (non-par)", policyType="ENDOWMENT",
                policyStartDate="2022-11-20", policyMaturityDate="2043-11-20", premiumPaymentYears=10,
                premiumAmount=100_000, premiumFrequency="YEARLY", premiumsPaid=5,
                nextPremiumDueDate="2027-11-20", sumAssured=1_100_000,
                benefitIllustration=[{"dueDate": f"{y}-11-20", "amount": 110_000, "label": "Guaranteed income"}
                                     for y in range(2033, 2043)]
                + [{"dueDate": "2043-11-20", "amount": 1_000_000, "label": "Guaranteed maturity"}]),
        _policy(policyNumber="NS0019920034", insurer="Northstar Life Insurance",
                policyName="iSecure Term Plan", policyType="TERM",
                policyStartDate="2019-07-01", policyMaturityDate="2051-07-01", premiumPaymentYears=32,
                premiumAmount=14_500, premiumFrequency="YEARLY", premiumsPaid=8,
                nextPremiumDueDate="2027-07-01", sumAssured=10_000_000),
        _policy(policyNumber="NS0020071188", insurer="Northstar Life Insurance",
                policyName="Wealth Builder ULIP", policyType="ULIP",
                policyStartDate="2020-09-01", policyMaturityDate="2030-09-01", premiumPaymentYears=10,
                premiumAmount=150_000, premiumFrequency="YEARLY", premiumsPaid=7,
                nextPremiumDueDate="2027-09-01", sumAssured=1_500_000, fundValue=1_320_000,
                annualChargesPct=0.021),
    ]


def all_fi_data() -> list[dict]:
    return mutual_funds() + insurance()
