"""Capital-gains classification and FY-level tax computation for mutual funds."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .. import config as C
from ..models import AssetClass, Lot, Scheme
from .finance import long_term_date

# Gain buckets
EQ_ST = "EQUITY_STCG"      # 20%
EQ_LT = "EQUITY_LTCG"      # 12.5% over exemption
OTHER_LT = "OTHER_LTCG"    # 12.5%
SLAB = "SLAB"              # marginal slab rate (debt specified MF, non-equity short-term)

LONG_TERM = {EQ_LT, OTHER_LT}


def lt_months(scheme: Scheme) -> int | None:
    """Months after which a lot becomes long-term; None if it never does."""
    if scheme.asset_class == AssetClass.EQUITY:
        return C.EQUITY_LTCG_MONTHS
    return C.OTHER_LTCG_MONTHS


def long_term_from(scheme: Scheme, lot: Lot) -> date | None:
    if scheme.asset_class == AssetClass.DEBT and lot.purchase_date >= C.SPECIFIED_MF_CUTOFF:
        return None  # specified MF: always taxed at slab
    return long_term_date(lot.purchase_date, lt_months(scheme))


def classify(scheme: Scheme, lot: Lot, sale_date: date) -> str:
    ltd = long_term_from(scheme, lot)
    is_lt = ltd is not None and sale_date >= ltd
    if scheme.asset_class == AssetClass.EQUITY:
        return EQ_LT if is_lt else EQ_ST
    return OTHER_LT if is_lt else SLAB


def cost_basis(scheme: Scheme, lot: Lot, sale_nav: float) -> float:
    """Per-unit cost, applying the 31-Jan-2018 grandfathering rule for equity funds."""
    if (
        scheme.asset_class == AssetClass.EQUITY
        and lot.purchase_date <= C.GRANDFATHER_DATE
        and scheme.nav_2018_01_31
    ):
        return max(lot.cost_nav, min(scheme.nav_2018_01_31, sale_nav))
    return lot.cost_nav


def rate_for(bucket: str, slab_rate: float) -> float:
    return {EQ_ST: C.EQUITY_STCG_RATE, EQ_LT: C.EQUITY_LTCG_RATE,
            OTHER_LT: C.OTHER_LTCG_RATE, SLAB: slab_rate}[bucket]


def terminal_bucket(asset_class: AssetClass, purchase: date) -> str:
    """Bucket that applies to a long-held position at the end of the horizon."""
    if asset_class == AssetClass.EQUITY:
        return EQ_LT
    if asset_class == AssetClass.DEBT and purchase >= C.SPECIFIED_MF_CUTOFF:
        return SLAB
    return OTHER_LT


@dataclass
class FYTax:
    fy: int
    gains: dict[str, float] = field(default_factory=dict)          # gross gains per bucket
    st_loss: float = 0.0
    lt_loss: float = 0.0
    exemption_used: float = 0.0
    taxable: dict[str, float] = field(default_factory=dict)
    tax: float = 0.0
    carry_forward_st_loss: float = 0.0
    carry_forward_lt_loss: float = 0.0


def compute_fy_tax(fy: int, realised: list[tuple[str, float]], slab_rate: float,
                   exemption_available: float = C.EQUITY_LTCG_EXEMPTION) -> FYTax:
    """Net gains/losses for one FY using the set-off rules and return tax incl. cess.

    realised: (bucket, gain) pairs; negative gain = loss. Short-term losses (EQ_ST, SLAB)
    can be set off against any gain; long-term losses only against long-term gains.
    Losses are applied to the highest-taxed gains first.
    """
    res = FYTax(fy=fy)
    gains = {EQ_ST: 0.0, EQ_LT: 0.0, OTHER_LT: 0.0, SLAB: 0.0}
    for bucket, g in realised:
        if g >= 0:
            gains[bucket] += g
        elif bucket in LONG_TERM:
            res.lt_loss += -g
        else:
            res.st_loss += -g
    res.gains = dict(gains)
    net = dict(gains)

    # LT losses: against OTHER_LT first (no exemption there), then EQ_LT.
    lt_loss = res.lt_loss
    for b in (OTHER_LT, EQ_LT):
        use = min(lt_loss, net[b])
        net[b] -= use
        lt_loss -= use
    # ST losses: highest rate first.
    order = sorted([EQ_ST, SLAB, OTHER_LT, EQ_LT], key=lambda b: -rate_for(b, slab_rate))
    st_loss = res.st_loss
    for b in order:
        use = min(st_loss, net[b])
        net[b] -= use
        st_loss -= use

    res.exemption_used = min(max(exemption_available, 0.0), net[EQ_LT])
    net[EQ_LT] -= res.exemption_used
    res.taxable = net
    res.tax = sum(v * rate_for(b, slab_rate) for b, v in net.items()) * (1 + C.HEALTH_EDU_CESS)
    res.carry_forward_st_loss = st_loss
    res.carry_forward_lt_loss = lt_loss
    return res
