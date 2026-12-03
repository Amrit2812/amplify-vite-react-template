"""Mutual-fund 'second opinion': allocation, cost, overlap, performance, suitability."""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from .. import config as C
from ..models import AssetClass, ClientProfile, Holding, Plan, Scheme

# Effective equity share by asset class, used for the risk-profile check.
EQUITY_SHARE = {AssetClass.EQUITY: 0.95, AssetClass.HYBRID: 0.55,
                AssetClass.DEBT: 0.0, AssetClass.OTHER: 0.2}
OVERLAP_FLAG = 0.40
UNDERPERF_FLAG = 0.015       # trailing category by >1.5 pp p.a.
MAX_FUNDS = 8


def _flag(severity: str, title: str, detail: str, action: str) -> dict:
    return dict(severity=severity, title=title, detail=detail, action=action)


def overlap(a: Scheme, b: Scheme) -> float:
    common = set(a.top_holdings) & set(b.top_holdings)
    return sum(min(a.top_holdings[k], b.top_holdings[k]) for k in common)


def review(holdings: list[Holding], client: ClientProfile, schemes: dict[str, Scheme]) -> dict:
    total = sum(h.value for h in holdings) or 1.0
    flags: list[dict] = []

    by_class: dict[str, float] = defaultdict(float)
    by_category: dict[str, list[Holding]] = defaultdict(list)
    for h in holdings:
        by_class[h.scheme.asset_class.value] += h.value
        by_category[h.scheme.category].append(h)

    # --- cost -----------------------------------------------------------------
    regular = [h for h in holdings if h.scheme.plan == Plan.REGULAR]
    reg_value = sum(h.value for h in regular)
    weighted_ter = sum(h.value * h.scheme.ter for h in holdings) / total
    commission_drag = 0.0
    for h in regular:
        d = schemes.get(h.scheme.direct_isin or "")
        if d:
            commission_drag += h.value * (h.scheme.ter - d.ter)
    if regular:
        flags.append(_flag(
            "HIGH", f"{len(regular)} of {len(holdings)} funds are Regular plans",
            f"₹{reg_value:,.0f} ({reg_value / total:.0%} of the portfolio) pays distributor "
            f"commission of about ₹{commission_drag:,.0f} a year through higher expense ratios.",
            "Move to Direct plans using the tax-aware switch plan."))

    # --- concentration / duplication --------------------------------------------
    if len(holdings) > MAX_FUNDS:
        flags.append(_flag("MEDIUM", f"{len(holdings)} funds — over-diversified",
                           "Beyond 6–8 funds additional schemes mostly add overlap and tracking effort.",
                           "Consolidate into fewer funds while switching to Direct."))
    for cat, hs in by_category.items():
        if len(hs) > 1:
            names = ", ".join(h.scheme.name for h in hs)
            flags.append(_flag("MEDIUM", f"{len(hs)} funds in {cat}",
                               f"{names} serve the same role.",
                               "Keep the stronger performer (in its Direct plan) and merge the rest into it."))

    # --- overlap -----------------------------------------------------------------
    eq = [h for h in holdings if h.scheme.top_holdings]
    overlaps = []
    for a, b in combinations(eq, 2):
        o = overlap(a.scheme, b.scheme)
        overlaps.append(dict(a=a.scheme.name, b=b.scheme.name, overlap=o))
        if o >= OVERLAP_FLAG:
            flags.append(_flag("MEDIUM", f"High overlap: {a.scheme.name} / {b.scheme.name}",
                               f"{o:.0%} of top-holding weight is common.",
                               "These behave almost like one fund; consider keeping one."))

    # --- performance ---------------------------------------------------------------
    perf = []
    for h in holdings:
        s = h.scheme
        gap3 = (s.return_3y - s.category_return_3y) if s.return_3y is not None and s.category_return_3y is not None else None
        gap5 = (s.return_5y - s.category_return_5y) if s.return_5y is not None and s.category_return_5y is not None else None
        perf.append(dict(scheme=s.name, category=s.category, return_3y=s.return_3y,
                         category_3y=s.category_return_3y, gap_3y=gap3,
                         return_5y=s.return_5y, category_5y=s.category_return_5y, gap_5y=gap5))
        if gap3 is not None and gap3 < -UNDERPERF_FLAG and (gap5 is None or gap5 < 0):
            flags.append(_flag("HIGH", f"Consistent underperformer: {s.name}",
                               f"Trails its category by {-gap3:.1%} p.a. over 3 years"
                               + (f" and {-gap5:.1%} over 5 years." if gap5 is not None else "."),
                               "Rather than switching into the same fund's Direct plan, the advisor "
                               "may redirect this money to a better fund or index fund in the category "
                               "(the tax impact is the same)."))

    # --- suitability ---------------------------------------------------------------
    eq_share = sum(h.value * EQUITY_SHARE[h.scheme.asset_class] for h in holdings) / total
    lo, hi = C.RISK_PROFILE_EQUITY_BAND[client.risk_profile.value]
    if not lo <= eq_share <= hi:
        direction = "above" if eq_share > hi else "below"
        flags.append(_flag("HIGH", "Asset allocation outside risk profile",
                           f"Effective equity exposure {eq_share:.0%} is {direction} the "
                           f"{lo:.0%}–{hi:.0%} band for a {client.risk_profile.value.lower()} investor.",
                           "Rebalance as part of the switch — new Direct purchases can be directed to the "
                           "under-weight asset class at no extra tax cost."))

    # --- ELSS under new regime -------------------------------------------------------
    elss = [h for h in holdings if h.scheme.lock_in_years and h.sip_active]
    if elss and client.tax_regime.value == "NEW":
        flags.append(_flag("MEDIUM", "ELSS SIP running under the new tax regime",
                           "Section 80C deductions are not available in the new regime, so the 3-year "
                           "lock-in buys no tax benefit.",
                           "Redirect the SIP to a flexi-cap or index fund (Direct)."))

    # Long-run cost of staying in regular plans (₹, future value)
    years = client.horizon_years
    r = C.DEFAULT_EXPECTED_RETURN["EQUITY"]
    drag_fv = 0.0
    for h in regular:
        d = schemes.get(h.scheme.direct_isin or "")
        if d:
            drag_fv += h.value * ((1 + r - d.ter) ** years - (1 + r - h.scheme.ter) ** years)

    sev_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    flags.sort(key=lambda f: sev_order[f["severity"]])
    score = max(0, 100 - sum({"HIGH": 15, "MEDIUM": 7, "LOW": 3}[f["severity"]] for f in flags))

    return dict(
        total_value=total, fund_count=len(holdings), health_score=score,
        allocation={k: v / total for k, v in by_class.items()},
        effective_equity=eq_share, target_equity_band=[lo, hi],
        weighted_ter=weighted_ter, annual_commission=commission_drag,
        regular_share=reg_value / total, commission_cost_over_horizon=drag_fv,
        flags=flags, performance=perf,
        overlaps=sorted(overlaps, key=lambda x: -x["overlap"]),
        holdings=[dict(folio=h.folio, scheme=h.scheme.name, isin=h.isin, amc=h.scheme.amc,
                       category=h.scheme.category, asset_class=h.scheme.asset_class.value,
                       plan=h.scheme.plan.value, units=h.units, nav=h.nav, value=h.value,
                       cost=h.cost, gain=h.value - h.cost, ter=h.scheme.ter,
                       weight=h.value / total, sip_active=h.sip_active, sip_amount=h.sip_amount)
                  for h in sorted(holdings, key=lambda x: -x.value)],
    )
