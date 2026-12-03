"""Date and cash-flow helpers."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable


def years_between(d0: date, d1: date) -> float:
    return (d1 - d0).days / 365.25


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    m += 1
    # clamp day
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise ValueError(d)


def add_years(d: date, years: int) -> date:
    return add_months(d, 12 * years)


def fy_start_year(d: date) -> int:
    """Indian financial year (Apr–Mar) identified by its starting calendar year."""
    return d.year if d.month >= 4 else d.year - 1


def fy_label(start_year: int) -> str:
    return f"FY{start_year}-{str(start_year + 1)[-2:]}"


def next_fy_starts(d: date, count: int = 2) -> list[date]:
    first = fy_start_year(d) + 1
    return [date(first + i, 4, 1) for i in range(count)]


def long_term_date(purchase: date, months: int) -> date:
    """First date on which a holding is 'more than `months` months' old."""
    return add_months(purchase, months) + timedelta(days=1)


def xirr(flows: Iterable[tuple[date, float]], guess: float = 0.08) -> float | None:
    """Annualised IRR for dated cash flows. Returns None if no sign change / no root."""
    flows = sorted(flows)
    if not flows:
        return None
    if not (any(a < 0 for _, a in flows) and any(a > 0 for _, a in flows)):
        return None
    t0 = flows[0][0]
    ts = [years_between(t0, d) for d, _ in flows]
    amts = [a for _, a in flows]

    def npv(r: float) -> float:
        return sum(a / (1 + r) ** t for a, t in zip(amts, ts))

    lo, hi = -0.99, 10.0
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        if abs(f_mid) < 1e-6:
            break
        if f_lo * f_mid < 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def fv(amount: float, rate: float, years: float) -> float:
    return amount * (1 + rate) ** max(years, 0.0)
