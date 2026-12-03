"""Rebuild a benefit illustration for a traditional policy the client already holds.

Given the product's published terms (bonus rates, survival-benefit schedule, GSV factor
tables, paid-up rules) and the policy's own data, project for any future date:
  * vested bonus, survival benefits and maturity value,
  * surrender value = max(GSV, SSV),
  * paid-up benefits if premiums stop.

Three surrender regimes apply by issue date:
  LEGACY_2013  (< 1-Feb-2020)  surrender/paid-up after 3 years; GSV 30% of premiums excl. year 1
  REG_2019     (< 1-Oct-2024)  after 2 years; LIC standard GSV table; SSV insurer-set (estimated)
  REG_2024     (>= 1-Oct-2024) SSV after 1 year = PV of paid-up benefits at <= G-sec + 50bps
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from ..models import Policy, PolicyType
from .finance import add_years, years_between

LIB_PATH = Path(__file__).resolve().parent.parent / "data" / "insurance_products.json"
REG_2019_FROM = date(2020, 2, 1)
REG_2024_FROM = date(2024, 10, 1)
SCENARIOS = ("low", "base", "high")


@lru_cache
def library() -> dict:
    return json.loads(LIB_PATH.read_text())


def product(code: str) -> dict:
    for p in library()["products"]:
        if p["code"] == code:
            return p
    raise KeyError(code)


def match_product(policy: Policy) -> tuple[dict, str]:
    """Find the product for a policy from its plan number / name. Returns (product, how)."""
    if policy.product_code:
        return product(policy.product_code), "selected"
    if policy.policy_type == PolicyType.TERM or policy.policy_type == PolicyType.ULIP:
        raise ValueError("not a traditional plan")
    name = (policy.plan_name or "").lower()
    num = policy.plan_number or (re.search(r"\b(7|8|9)\d\d\b", name) or [None])[0]
    for p in library()["products"]:
        if num and num in p["plan_numbers"]:
            return p, f"plan no. {num}"
    for p in library()["products"]:
        if p["match"] and all(m in name for m in p["match"]) and p["insurer"].lower() in (policy.insurer or "").lower():
            return p, "plan name"
    if policy.future_benefits and policy.policy_type not in (PolicyType.MONEY_BACK,):
        return product("GENERIC-GUARANTEED"), "contractual schedule"
    return product("GENERIC-PAR"), "generic (no product match)"


def lic_gsv_factor(policy_year: int, term: int) -> float:
    """LIC standard GSV factor on premiums (fits every LIC table parsed: 714, 720, 736)."""
    if policy_year <= 1:
        return 0.0
    if policy_year >= term - 1:
        return 0.90
    if policy_year == 2:
        return 0.30
    if policy_year == 3:
        return 0.35
    if policy_year <= 7:
        return 0.50
    return min(0.90, 0.50 + (policy_year - 7) * 0.30 / max(term - 8, 1))


def bonus_gsv_factor(years_to_maturity: float) -> float:
    vals = library()["gsv_bonus_factor_by_years_to_maturity"]["values"]
    n = max(0, int(round(years_to_maturity)))
    return (vals[n] if n < len(vals) else vals[-1] - 0.1 * (n - len(vals) + 1)) / 100


@dataclass
class Projector:
    policy: Policy
    prod: dict
    scenario: str = "base"
    entry_age_default: int = 35

    # ---- product parameters ------------------------------------------------------
    @property
    def T(self) -> int:
        return self.policy.term_years

    @property
    def ppt(self) -> int:
        return self.policy.premium_paying_term_years

    @property
    def SA(self) -> float:
        return self.policy.sum_assured

    @property
    def regime(self) -> str:
        s = self.policy.start_date
        return "REG_2024" if s >= REG_2024_FROM else "REG_2019" if s >= REG_2019_FROM else "LEGACY_2013"

    @property
    def min_years_for_value(self) -> int:
        return {"REG_2024": 1, "REG_2019": 2, "LEGACY_2013": 3}[self.regime]

    def srb_rate(self) -> float:
        """Simple reversionary bonus per 1000 SA per year for this scenario."""
        if self.prod["kind"] == "NONPAR_GUARANTEED":
            return 0.0
        if self.policy.bonus_rate is not None:
            base = self.policy.bonus_rate
            lo, hi = base * 0.85, base * 1.05
        else:
            band = next(b for b in self.prod["srb"] if self.T <= b["max_term"])
            lo, hi = band["range"]
            extra = self.prod.get("srb_sa_bonus_5l", 0) if self.SA >= 500_000 else 0
            lo, hi = lo + extra, hi + extra
            base = (lo + hi) / 2
            lo *= 0.9   # stress: further 10% cut in future declarations
        return {"low": lo, "base": base, "high": hi}[self.scenario]

    def fab_rate(self) -> float:
        if self.scenario == "low":
            return 0.0
        rate = 0.0
        for f in self.prod.get("fab", []):
            if self.T >= f["min_term"]:
                rate = f["rate"]
        return rate * (1.0 if self.scenario == "base" else 1.1)

    def bonus_per_year(self) -> float:
        return self.SA * self.srb_rate() / 1000

    # ---- timeline helpers ------------------------------------------------------------
    def year_end(self, y: int) -> date:
        return add_years(self.policy.start_date, y)

    def premium_due(self, k: int) -> date:
        """Due date of the k-th premium (1-based)."""
        return add_years(self.policy.start_date, k - 1)

    def completed_years(self, on: date) -> int:
        y = max(0, int(years_between(self.policy.start_date, on)) - 1)
        while add_years(self.policy.start_date, y + 1) <= on:
            y += 1
        return y

    def in_force_years(self, on: date, premiums_paid: int) -> int:
        """Completed policy years for which the policy was in force (bonuses accrued)."""
        done = self.completed_years(on)
        return done if premiums_paid >= min(done, self.ppt) else premiums_paid

    def survival_schedule(self) -> list[tuple[int, float]]:
        return [(sb["year"], sb["pct_sa"] * self.SA) for sb in self.prod.get("survival_benefits", [])]

    def vested_bonus(self, on: date, years_in_force: int | None = None) -> float:
        """Bonus vested by `on`; bonuses vest at each completed policy year while in force."""
        yrs = self.completed_years(on) if years_in_force is None else years_in_force
        yrs = min(yrs, self.T)
        today_yrs = self.completed_years(self._today)
        if self.policy.accrued_bonus and yrs >= today_yrs:
            return self.policy.accrued_bonus + (yrs - today_yrs) * self.bonus_per_year()
        return yrs * self.bonus_per_year()

    _today: date = date.today()

    def with_today(self, today: date) -> "Projector":
        self._today = today
        return self

    # ---- benefits ------------------------------------------------------------------------
    def continue_flows(self, from_date: date, premiums_paid: int) -> list[tuple[date, float, str]]:
        """Cash flows from `from_date` if every remaining premium is paid."""
        flows: list[tuple[date, float, str]] = []
        for k in range(premiums_paid + 1, self.ppt + 1):
            d = self.premium_due(k)
            if d >= from_date:
                flows.append((d, -self.policy.annual_premium, "premium"))
        if self.prod["kind"] == "NONPAR_GUARANTEED" or (self.policy.future_benefits and self.prod["code"].startswith("GENERIC")):
            flows += [(b.due_date, b.amount, b.label or "benefit") for b in self.policy.future_benefits if b.due_date >= from_date]
            return sorted(flows)
        for y, amt in self.survival_schedule():
            d = self.year_end(y)
            if d >= from_date and y < self.T:
                flows.append((d, amt, f"survival benefit (yr {y})"))
        mat = self.prod["maturity_pct_sa"] * self.SA + self.vested_bonus(self.year_end(self.T), self.T) \
            + self.SA * self.fab_rate() / 1000
        flows.append((self.policy.maturity_date, mat, "maturity"))
        if self.prod.get("post_maturity_cover_to_age"):
            age = self.policy.entry_age or self.entry_age_default
            death = add_years(self.policy.start_date, max(85 - age, self.T + 1))
            flows.append((death, self.SA, "free cover after maturity (valued at age 85)"))
        return sorted(flows)

    def paid_up_flows(self, stop_date: date, premiums_paid: int) -> list[tuple[date, float, str]]:
        """Benefits if premiums stop at `stop_date` after `premiums_paid` premiums."""
        if premiums_paid < self.min_years_for_value:
            return []
        r = premiums_paid / self.ppt
        vb = self.vested_bonus(stop_date, self.in_force_years(stop_date, premiums_paid))
        if self.prod["kind"] == "NONPAR_GUARANTEED" or (self.policy.future_benefits and self.prod["code"].startswith("GENERIC")):
            return [(b.due_date, b.amount * r, "paid-up " + (b.label or "benefit"))
                    for b in self.policy.future_benefits if b.due_date >= stop_date]
        sbs = self.survival_schedule()
        if sbs:  # LIC money-back rule: SBs folded into a reduced maturity amount
            total_sb = sum(a for _, a in sbs)
            paid_sb = sum(a for y, a in sbs if self.year_end(y) <= stop_date)
            mat = (self.prod["maturity_pct_sa"] * self.SA + total_sb) * r - paid_sb + vb
        else:
            mat = self.prod["maturity_pct_sa"] * self.SA * r + vb
        flows = [(self.policy.maturity_date, max(mat, 0.0), "paid-up maturity")]
        if self.prod.get("post_maturity_cover_to_age"):
            age = self.policy.entry_age or self.entry_age_default
            flows.append((add_years(self.policy.start_date, max(85 - age, self.T + 1)), self.SA * r,
                          "reduced free cover after maturity"))
        return flows

    def ssv_discount(self) -> float:
        m = library()["market"]
        return m["gsec_10y"] + m["ssv_spread_post_2024"] if self.regime == "REG_2024" else m["legacy_ssv_discount"]

    def surrender_value(self, on: date, premiums_paid: int, policy_year: int | None = None) -> float:
        if premiums_paid < self.min_years_for_value:
            return 0.0
        done = self.completed_years(on)
        on_anniversary = add_years(self.policy.start_date, done) == on
        py = policy_year or max(1, done if on_anniversary else done + 1)  # anniversary => year just completed
        P = self.policy.annual_premium
        vb = self.vested_bonus(on, self.in_force_years(on, premiums_paid))
        m = years_between(on, self.policy.maturity_date)
        sb_paid = sum(a for y, a in self.survival_schedule() if self.year_end(y) <= on)
        sb_paid = max(sb_paid, self.policy.survival_benefits_paid)
        if self.regime == "LEGACY_2013":
            gsv = 0.30 * max(premiums_paid - 1, 0) * P - sb_paid
        else:
            gsv = lic_gsv_factor(py, self.T) * premiums_paid * P - sb_paid
        gsv = max(gsv, 0.0) + (vb * bonus_gsv_factor(m) if py >= 3 else 0.0)
        d = self.ssv_discount()
        pu = self.paid_up_flows(on, premiums_paid)
        if py < 3:  # LIC's filed illustration: no value for vested bonus in policy years 1-2
            pu = [(dt, a - (vb if label == "paid-up maturity" else 0), label) for dt, a, label in pu]
        ssv = sum(a / (1 + d) ** max(years_between(on, dt), 0)
                  for dt, a, label in pu if "after maturity" not in label)
        return max(gsv, ssv)

    # ---- full year-by-year illustration -----------------------------------------------------
    def illustration(self) -> list[dict]:
        rows = []
        cum = 0.0
        for y in range(1, self.T + 1):
            if y <= self.ppt:
                cum += self.policy.annual_premium
            paid = min(y, self.ppt)
            end = self.year_end(y)
            vb = self.vested_bonus(end, y)
            sv = self.surrender_value(end, paid, policy_year=y) if y < self.T else None
            pu = sum(a for _, a, l in self.paid_up_flows(end, paid) if "after maturity" not in l) if y < self.T else None
            rows.append(dict(year=y, date=end.isoformat(), premiums_paid=cum, vested_bonus=vb,
                             surrender_value=sv, paid_up_value=pu,
                             death_benefit=self.SA + vb))
        return rows
