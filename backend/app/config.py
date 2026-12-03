"""Tax rules and planning assumptions.

Every number here is a parameter the RIA must verify before advice is issued.
Rates reflect the capital-gains regime introduced by the Finance (No. 2) Act 2024
(effective 23-Jul-2024) as carried into the Income-tax Act, 2025 (in force from
1-Apr-2026). Section references in comments use the familiar 1961-Act numbers
for readability; map them to the 2025 Act equivalents in client-facing reports.
"""
from datetime import date

TAX_RULES_VERSION = "FY2026-27 / v1"

# ---- Mutual funds -----------------------------------------------------------
EQUITY_STCG_RATE = 0.20            # s.111A equivalent
EQUITY_LTCG_RATE = 0.125           # s.112A equivalent
EQUITY_LTCG_EXEMPTION = 125_000    # per financial year, per individual
EQUITY_LTCG_MONTHS = 12
GRANDFATHER_DATE = date(2018, 1, 31)   # FMV step-up for units bought on/before

OTHER_LTCG_RATE = 0.125            # hybrid / FoF / gold / international, no indexation
OTHER_LTCG_MONTHS = 24

# Debt funds bought on/after this date are "specified MF": slab rate, always short-term.
SPECIFIED_MF_CUTOFF = date(2023, 4, 1)

HEALTH_EDU_CESS = 0.04
STT_EQUITY_REDEMPTION = 0.00001    # 0.001% on equity-oriented fund redemption
STAMP_DUTY_PURCHASE = 0.00005      # 0.005% on MF purchases

# ---- Life insurance ---------------------------------------------------------
# s.10(10D): maturity/surrender exempt only if premium <= x% of sum assured.
PREMIUM_TO_SA_LIMIT_POST_2012 = 0.10   # policies issued on/after 1-Apr-2012
PREMIUM_TO_SA_LIMIT_PRE_2012 = 0.20
POLICY_2012_CUTOFF = date(2012, 4, 1)
# Non-ULIP policies issued on/after 1-Apr-2023 with aggregate annual premium > 5L: taxable.
NON_ULIP_AGG_PREMIUM_CUTOFF_DATE = date(2023, 4, 1)
NON_ULIP_AGG_PREMIUM_LIMIT = 500_000
# ULIPs issued on/after 1-Feb-2021 with aggregate annual premium > 2.5L: taxable as capital gains.
ULIP_AGG_PREMIUM_CUTOFF_DATE = date(2021, 2, 1)
ULIP_AGG_PREMIUM_LIMIT = 250_000
# s.80C(5): deduction reversed if policy terminated within N years (old regime only).
SEC80C_REVERSAL_YEARS_TRADITIONAL = 2
SEC80C_REVERSAL_YEARS_ULIP = 5
ULIP_LOCK_IN_YEARS = 5

# ---- Planning defaults (overridable per client) -----------------------------
DEFAULT_EXPECTED_RETURN = {        # gross, pre-expense, annualised
    "EQUITY": 0.12,
    "HYBRID": 0.10,
    "DEBT": 0.07,
    "OTHER": 0.09,
}
DEFAULT_HORIZON_YEARS = 10
DEFAULT_SLAB_RATE = 0.30
# Minimum after-tax terminal gain (₹) for the planner to recommend waiting
# instead of switching immediately. Avoids recommending a 2-month wait for ₹50.
MIN_BENEFIT_TO_WAIT = 1_000
MIN_BENEFIT_TO_WAIT_PCT = 0.0025   # ...or 0.25% of the lot's value, whichever is lower

# Equity allocation band by risk profile (min, max) used in the portfolio review.
RISK_PROFILE_EQUITY_BAND = {
    "CONSERVATIVE": (0.10, 0.35),
    "MODERATE": (0.35, 0.65),
    "AGGRESSIVE": (0.65, 0.90),
}

# Indicative annual term premium per ₹1 crore cover for a healthy non-smoker,
# by age band. Used only to price "surrender + buy term" alternatives; the RIA
# should replace with real quotes.
TERM_PREMIUM_PER_CRORE = [
    (30, 9_000), (35, 11_500), (40, 16_000), (45, 24_000),
    (50, 38_000), (55, 60_000), (60, 95_000),
]
