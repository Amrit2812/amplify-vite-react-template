"""Internal domain models (normalised from Account Aggregator FI data)."""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class AssetClass(str, Enum):
    EQUITY = "EQUITY"      # >= 65% domestic equity (incl. ELSS, index, arbitrage)
    DEBT = "DEBT"          # >= 65% debt / money market (specified MF)
    HYBRID = "HYBRID"      # 35-65% equity
    OTHER = "OTHER"        # gold, international FoF, etc.


class Plan(str, Enum):
    REGULAR = "REGULAR"
    DIRECT = "DIRECT"


class RiskProfile(str, Enum):
    CONSERVATIVE = "CONSERVATIVE"
    MODERATE = "MODERATE"
    AGGRESSIVE = "AGGRESSIVE"


class TaxRegime(str, Enum):
    OLD = "OLD"
    NEW = "NEW"


class ClientProfile(BaseModel):
    name: str = "Client"
    age: int = 40
    annual_income: float = 2_400_000
    slab_rate: float = Field(0.30, description="Marginal income-tax slab rate, excl. cess")
    tax_regime: TaxRegime = TaxRegime.NEW
    risk_profile: RiskProfile = RiskProfile.MODERATE
    horizon_years: int = 10
    dependents: int = 2
    liabilities: float = 0
    existing_term_cover: float = 0          # cover held outside AA-linked policies
    # Gains already realised elsewhere in the current FY (eat into the 1.25L exemption)
    realised_equity_ltcg_this_fy: float = 0


class Scheme(BaseModel):
    isin: str
    amfi_code: str
    name: str
    amc: str
    category: str
    asset_class: AssetClass
    plan: Plan
    ter: float                               # annual, as fraction (0.0175 = 1.75%)
    direct_isin: Optional[str] = None        # for regular plans
    exit_load_days: int = 0
    exit_load_pct: float = 0.0
    lock_in_years: int = 0                   # 3 for ELSS
    return_3y: Optional[float] = None
    return_5y: Optional[float] = None
    category_return_3y: Optional[float] = None
    category_return_5y: Optional[float] = None
    nav_2018_01_31: Optional[float] = None   # grandfathering FMV
    top_holdings: dict[str, float] = {}      # stock -> weight (for overlap)


class Transaction(BaseModel):
    txn_date: date
    txn_type: str        # BUY / SELL / SIP / SWITCH_IN / SWITCH_OUT
    units: float
    nav: float
    amount: float


class Lot(BaseModel):
    purchase_date: date
    units: float
    cost_nav: float

    @property
    def cost(self) -> float:
        return self.units * self.cost_nav


class Holding(BaseModel):
    folio: str
    isin: str
    scheme: Scheme
    units: float
    nav: float
    nav_date: date
    transactions: list[Transaction] = []
    lots: list[Lot] = []
    sip_active: bool = False
    sip_amount: float = 0

    @property
    def value(self) -> float:
        return self.units * self.nav

    @property
    def cost(self) -> float:
        return sum(l.cost for l in self.lots)


class PolicyType(str, Enum):
    TERM = "TERM"
    ENDOWMENT = "ENDOWMENT"
    MONEY_BACK = "MONEY_BACK"
    WHOLE_LIFE = "WHOLE_LIFE"
    ULIP = "ULIP"
    PENSION = "PENSION"


class Benefit(BaseModel):
    due_date: date
    amount: float
    label: str = "Survival benefit"


class Policy(BaseModel):
    policy_number: str
    insurer: str
    plan_name: str
    policy_type: PolicyType
    start_date: date
    maturity_date: date
    premium_paying_term_years: int
    annual_premium: float
    sum_assured: float
    premiums_paid: int
    next_premium_date: Optional[date] = None
    # --- enrichment (AA feeds rarely carry these; advisor / client can supply) ---
    product_code: Optional[str] = None       # key into insurance_products.json
    plan_number: Optional[str] = None        # e.g. LIC table no. 736
    uin: Optional[str] = None
    entry_age: Optional[int] = None
    accrued_bonus: float = 0                 # vested bonus from the latest bonus statement (0 = estimate)
    bonus_rate: Optional[float] = None       # override: SRB per 1000 SA per year
    survival_benefits_paid: float = 0
    future_benefits: list[Benefit] = []      # contractual schedule (non-par plans / custom)
    surrender_value: Optional[float] = None  # insurer quote (today)
    surrender_value_is_estimate: bool = False
    paid_up_value: Optional[float] = None
    fund_value: Optional[float] = None       # ULIP
    annual_charges_pct: Optional[float] = None
    riders: list[str] = []
    loan_outstanding: float = 0

    @property
    def term_years(self) -> int:
        return round((self.maturity_date - self.start_date).days / 365.25)
