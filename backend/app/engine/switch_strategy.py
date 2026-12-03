"""Tax-aware Regular -> Direct switch planner.

A switch is a redemption + fresh purchase, so it is a taxable event. For every open lot
the planner compares after-tax wealth at the end of the client's horizon under:

  * STAY      – never switch; pay the higher regular-plan TER for the whole horizon,
                pay capital-gains tax once at the end.
  * SWITCH@t  – switch on candidate date t (today, the day the lot turns long-term,
                the day exit load ends, ELSS lock-in end, or the start of the next FY
                so that a fresh Rs 1.25L equity LTCG exemption is available).

Waiting is only recommended when it beats switching today by MIN_BENEFIT_TO_WAIT.
Redemptions within a folio are FIFO, so lot switch dates are forced to be
non-decreasing within a holding.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .. import config as C
from ..models import AssetClass, ClientProfile, Holding, Lot, Plan, Scheme
from . import tax as T
from .finance import add_years, fy_label, fy_start_year, next_fy_starts, years_between

PLANNING_WINDOW_YEARS = 3  # don't plan waits longer than this


@dataclass
class LotDecision:
    lot: Lot
    switch_date: date | None          # None => stay in regular plan
    bucket: str | None
    projected_value: float
    projected_gain: float
    exit_load: float
    est_tax: float
    exemption_used: float
    wealth_if_switch: float
    wealth_if_stay: float
    wealth_if_switch_today: float | None
    reason: str


@dataclass
class HoldingPlan:
    holding: Holding
    direct: Scheme
    annual_ter_saving: float
    decisions: list[LotDecision] = field(default_factory=list)
    sip_action: str | None = None

    @property
    def benefit_vs_stay(self) -> float:
        return sum(d.wealth_if_switch - d.wealth_if_stay for d in self.decisions)


def _expected_return(asset_class: AssetClass, overrides: dict | None) -> float:
    table = {**C.DEFAULT_EXPECTED_RETURN, **(overrides or {})}
    return table[asset_class.value]


def _terminal_tax(gain: float, bucket: str, slab: float) -> float:
    return max(gain, 0.0) * T.rate_for(bucket, slab) * (1 + C.HEALTH_EDU_CESS)


class SwitchPlanner:
    def __init__(self, client: ClientProfile, schemes: dict[str, Scheme], today: date,
                 return_overrides: dict | None = None):
        self.client = client
        self.schemes = schemes
        self.today = today
        self.horizon_end = add_years(today, max(client.horizon_years, 1))
        self.window_end = add_years(today, PLANNING_WINDOW_YEARS)
        self.returns = return_overrides
        cur = fy_start_year(today)
        self.exemption: dict[int, float] = defaultdict(lambda: float(C.EQUITY_LTCG_EXEMPTION))
        self.exemption[cur] = max(0.0, C.EQUITY_LTCG_EXEMPTION - client.realised_equity_ltcg_this_fy)

    # ---- single-lot evaluation -------------------------------------------------
    def _stay_wealth(self, h: Holding, lot: Lot, r: float) -> float:
        s = h.scheme
        n = years_between(self.today, self.horizon_end)
        g = r - s.ter
        nav_n = h.nav * (1 + g) ** n
        value = lot.units * nav_n
        basis = lot.units * T.cost_basis(s, lot, nav_n)
        bucket = T.terminal_bucket(s.asset_class, lot.purchase_date)
        return value - _terminal_tax(value - basis, bucket, self.client.slab_rate)

    def _switch_wealth(self, h: Holding, direct: Scheme, lot: Lot, r: float, when: date) -> dict:
        s = h.scheme
        t = years_between(self.today, when)
        n = years_between(self.today, self.horizon_end)
        nav_t = h.nav * (1 + r - s.ter) ** t
        value = lot.units * nav_t
        held_days = (when - lot.purchase_date).days
        exit_load = value * s.exit_load_pct if held_days < s.exit_load_days else 0.0
        stt = value * C.STT_EQUITY_REDEMPTION if s.asset_class == AssetClass.EQUITY else 0.0
        basis = lot.units * T.cost_basis(s, lot, nav_t)
        gain = value - exit_load - basis
        bucket = T.classify(s, lot, when)
        fy = fy_start_year(when)
        exemption_used = 0.0
        taxable = max(gain, 0.0)
        if bucket == T.EQ_LT and taxable > 0:
            exemption_used = min(taxable, self.exemption[fy])
            taxable -= exemption_used
        tax_now = taxable * T.rate_for(bucket, self.client.slab_rate) * (1 + C.HEALTH_EDU_CESS)
        reinvest = (value - exit_load - stt - tax_now) * (1 - C.STAMP_DUTY_PURCHASE)
        end_value = reinvest * (1 + r - direct.ter) ** (n - t)
        new_bucket = T.terminal_bucket(direct.asset_class, when)
        wealth = end_value - _terminal_tax(end_value - reinvest, new_bucket, self.client.slab_rate)
        return dict(when=when, wealth=wealth, value=value, gain=gain, bucket=bucket,
                    exit_load=exit_load, tax=tax_now, exemption_used=exemption_used, fy=fy)

    def _candidates(self, h: Holding, lot: Lot) -> list[date]:
        """Dates worth considering for this lot (all >= today and its unlock date)."""
        s = h.scheme
        cands = {self.today}
        unlock = self._unlock(h, lot)
        cands.add(unlock)
        if s.exit_load_days:
            cands.add(lot.purchase_date + timedelta(days=s.exit_load_days))
        ltd = T.long_term_from(s, lot)
        if ltd:
            cands.add(ltd)
        if s.asset_class == AssetClass.EQUITY:
            cands.update(next_fy_starts(max(self.today, unlock), 2))
        return sorted(d for d in cands
                      if max(self.today, unlock) <= d <= self.window_end and d < self.horizon_end)

    def _unlock(self, h: Holding, lot: Lot) -> date:
        if h.scheme.lock_in_years:
            return max(self.today, add_years(lot.purchase_date, h.scheme.lock_in_years))
        return self.today

    def _reason(self, h: Holding, lot: Lot, chosen: dict, first: dict) -> str:
        s = h.scheme
        when = chosen["when"]
        if when > self.today and when == self._unlock(h, lot):
            return f"ELSS lock-in: units bought {lot.purchase_date:%d-%b-%Y} unlock on {when:%d-%b-%Y}."
        if when == first["when"]:
            if chosen["gain"] < 0:
                return "Switch now: units are at a loss — booking it resets cost and the loss offsets other gains."
            if chosen["bucket"] == T.EQ_LT and chosen["exemption_used"] >= max(chosen["gain"], 0) - 1:
                return "Switch now: gain fully covered by this FY's ₹1.25L equity LTCG exemption."
            if chosen["bucket"] == T.EQ_LT:
                return "Switch now: lower expense ratio outweighs the long-term tax paid today."
            return "Switch now: expense saving over the horizon outweighs the tax/exit-load cost."
        notes = []
        ltd = T.long_term_from(s, lot)
        if ltd and when == ltd:
            notes.append(f"becomes long-term on {when:%d-%b-%Y}")
        if s.exit_load_days and chosen["exit_load"] == 0 and first["exit_load"] > 0:
            notes.append("exit load falls away")
        if when.month == 4 and when.day == 1 and s.asset_class == AssetClass.EQUITY:
            notes.append(f"fresh ₹1.25L LTCG exemption for {fy_label(when.year)}")
        why = "; ".join(notes) or "lower overall tax cost"
        return f"Wait until {when:%d-%b-%Y} ({why})."

    def _stay_reason(self, h: Holding, direct: Scheme, lot: Lot, locked: bool, blocked_by_fifo: bool) -> str:
        if locked:
            return "Locked in beyond the planning window — review later."
        if blocked_by_fifo:
            return "Stays: earlier units in this folio stay in Regular, and redemptions are FIFO."
        old_b = T.terminal_bucket(h.scheme.asset_class, lot.purchase_date)
        new_b = T.terminal_bucket(direct.asset_class, self.today)
        if old_b == T.OTHER_LT and new_b == T.SLAB:
            return ("Keep: these debt-fund units were bought before 1-Apr-2023 and qualify for 12.5% LTCG. "
                    "Switching would make the new units 'specified MF' units taxed at your slab rate.")
        return ("Stay in Regular: the tax cost of switching exceeds the expense saving over a "
                f"{self.client.horizon_years}-year horizon.")

    # ---- holding / portfolio --------------------------------------------------
    def plan_holding(self, h: Holding) -> HoldingPlan | None:
        """Split the folio's FIFO lot sequence into dated tranches.

        Walk candidate dates in order. On each date keep adding the next FIFO lot to the
        tranche unless that lot is better off waiting (or staying) by more than
        MIN_BENEFIT_TO_WAIT *and* that benefit exceeds what the later lots lose by being
        held back behind it (they cannot be redeemed first).
        """
        s = h.scheme
        if s.plan != Plan.REGULAR or not s.direct_isin or s.direct_isin not in self.schemes:
            return None
        direct = self.schemes[s.direct_isin]
        r = _expected_return(s.asset_class, self.returns)
        plan = HoldingPlan(holding=h, direct=direct,
                           annual_ter_saving=h.value * max(s.ter - direct.ter, 0.0))
        if h.sip_active:
            plan.sip_action = (
                f"Stop the ₹{h.sip_amount:,.0f}/month SIP in the Regular plan and register the same SIP "
                f"in {direct.name}. No tax impact — do this immediately."
            )
        lots = h.lots
        n = len(lots)
        stay = [self._stay_wealth(h, l, r) for l in lots]
        cands = [self._candidates(h, l) for l in lots]
        cache: dict[tuple[int, date], dict] = {}

        def w(i: int, d: date, live: bool = False) -> dict:
            # live=True uses the current exemption ledger; cached values are a snapshot
            if live:
                return self._switch_wealth(h, direct, lots[i], r, d)
            if (i, d) not in cache:
                cache[(i, d)] = self._switch_wealth(h, direct, lots[i], r, d)
            return cache[(i, d)]

        def best_from(i: int, d0: date) -> float:
            opts = [w(i, d)["wealth"] for d in cands[i] if d >= d0]
            return max(opts + [stay[i]])

        dates = sorted({d for c in cands for d in c})
        i = 0
        for d in dates:
            while i < n:
                if not cands[i] or d < cands[i][0]:
                    break
                now = w(i, d, live=True)
                later = [w(i, x) for x in cands[i] if x > d]
                best_later = max(later, key=lambda o: o["wealth"], default=None)
                wait_gain = best_later["wealth"] - now["wealth"] if best_later else float("-inf")
                stay_gain = stay[i] - now["wealth"]
                hold_gain = max(wait_gain, stay_gain)
                forced = ""
                threshold = min(C.MIN_BENEFIT_TO_WAIT, C.MIN_BENEFIT_TO_WAIT_PCT * now["value"])
                if hold_gain > threshold:
                    # What would the following lots lose if blocked behind lot i?
                    resume = best_later["when"] if wait_gain >= stay_gain else None
                    blocked = 0.0
                    for j in range(i + 1, n):
                        if self._unlock(h, lots[j]) > d:
                            continue
                        now_j = w(j, d)["wealth"]
                        after = best_from(j, resume) if resume else stay[j]
                        blocked += max(0.0, now_j - after)
                    if blocked <= hold_gain:
                        break  # lot i (and everything behind it) waits
                    forced = (f" Switched with this tranche: holding these units back would also hold back "
                              f"later units in the folio (FIFO), costing ≈ ₹{blocked - hold_gain:,.0f} more.")
                first = w(i, cands[i][0])
                if now["exemption_used"]:
                    self.exemption[now["fy"]] -= now["exemption_used"]
                reason = self._reason(h, lots[i], now, first) + forced
                if d > self.today and d not in cands[i] and not forced:
                    reason = f"Switches on {d:%d-%b-%Y} together with earlier units in the folio (FIFO)."
                plan.decisions.append(LotDecision(
                    lot=lots[i], switch_date=d, bucket=now["bucket"], projected_value=now["value"],
                    projected_gain=now["gain"], exit_load=now["exit_load"], est_tax=now["tax"],
                    exemption_used=now["exemption_used"], wealth_if_switch=now["wealth"],
                    wealth_if_stay=stay[i], wealth_if_switch_today=None, reason=reason))
                i += 1
        for j in range(i, n):
            locked = self._unlock(h, lots[j]) > self.window_end
            plan.decisions.append(LotDecision(
                lot=lots[j], switch_date=None, bucket=None, projected_value=lots[j].units * h.nav,
                projected_gain=lots[j].units * h.nav - lots[j].cost, exit_load=0, est_tax=0,
                exemption_used=0, wealth_if_switch=stay[j], wealth_if_stay=stay[j],
                wealth_if_switch_today=None,
                reason=self._stay_reason(h, direct, lots[j], locked, blocked_by_fifo=j > i)))
        return plan

    def plan(self, holdings: list[Holding]) -> dict:
        plans = []
        regular = [h for h in holdings if h.scheme.plan == Plan.REGULAR]
        # Biggest expense savings get first claim on the scarce LTCG exemption.
        for h in sorted(regular, key=lambda x: -x.value * x.scheme.ter):
            p = self.plan_holding(h)
            if p:
                plans.append(p)
        return self._summarise(plans)

    def _summarise(self, plans: list[HoldingPlan]) -> dict:
        by_fy: dict[int, list[tuple[str, float]]] = defaultdict(list)
        holdings_out = []
        for p in plans:
            tranches: dict[date | None, dict] = {}
            for d in p.decisions:
                key = d.switch_date
                tr = tranches.setdefault(key, dict(
                    date=key.isoformat() if key else None, units=0.0, current_value=0.0,
                    projected_value=0.0, gain=0.0, exit_load=0.0, est_tax=0.0,
                    exemption_used=0.0, buckets=set(), reasons=[], lots=0))
                tr["units"] += d.lot.units
                tr["current_value"] += d.lot.units * p.holding.nav
                tr["projected_value"] += d.projected_value
                tr["gain"] += d.projected_gain
                tr["exit_load"] += d.exit_load
                tr["est_tax"] += d.est_tax
                tr["exemption_used"] += d.exemption_used
                tr["lots"] += 1
                if d.bucket:
                    tr["buckets"].add(d.bucket)
                if d.reason not in tr["reasons"]:
                    tr["reasons"].append(d.reason)
                if d.switch_date:
                    by_fy[fy_start_year(d.switch_date)].append((d.bucket, d.projected_gain))
            tr_list = sorted(tranches.values(), key=lambda x: x["date"] or "9999")
            for tr in tr_list:
                tr["buckets"] = sorted(tr["buckets"])
            tr_list = _merge_monthly(tr_list)
            h = p.holding
            holdings_out.append(dict(
                folio=h.folio, scheme=h.scheme.name, isin=h.isin, category=h.scheme.category,
                direct_scheme=p.direct.name, direct_isin=p.direct.isin,
                value=h.value, regular_ter=h.scheme.ter, direct_ter=p.direct.ter,
                annual_ter_saving=p.annual_ter_saving,
                horizon_benefit=p.benefit_vs_stay, sip_action=p.sip_action, tranches=tr_list))

        fy_summary = []
        cur = fy_start_year(self.today)
        for fy in sorted(by_fy):
            avail = C.EQUITY_LTCG_EXEMPTION - (self.client.realised_equity_ltcg_this_fy if fy == cur else 0)
            res = T.compute_fy_tax(fy, by_fy[fy], self.client.slab_rate, max(avail, 0))
            fy_summary.append(dict(fy=fy_label(fy), gains=res.gains, st_loss=res.st_loss,
                                   lt_loss=res.lt_loss, exemption_used=res.exemption_used,
                                   taxable=res.taxable, tax=res.tax,
                                   carry_forward_loss=res.carry_forward_lt_loss + res.carry_forward_st_loss))
        total_value = sum(x["value"] for x in holdings_out)
        return dict(
            as_of=self.today.isoformat(), horizon_years=self.client.horizon_years,
            regular_value=total_value,
            annual_ter_saving=sum(x["annual_ter_saving"] for x in holdings_out),
            horizon_benefit=sum(x["horizon_benefit"] for x in holdings_out),
            total_tax=sum(f["tax"] for f in fy_summary),
            holdings=sorted(holdings_out, key=lambda x: -x["annual_ter_saving"]),
            fy_summary=fy_summary,
            assumptions=dict(expected_returns={**C.DEFAULT_EXPECTED_RETURN, **(self.returns or {})},
                             slab_rate=self.client.slab_rate, tax_rules=C.TAX_RULES_VERSION,
                             note="Future-dated tranches use projected NAVs; re-run the plan "
                                  "before executing each tranche."),
        )


def _kind(tr: dict) -> str | None:
    r = tr["reasons"][0] if tr["reasons"] else ""
    if tr["lots"] != 1 or not tr["date"]:
        return None
    if r.startswith("ELSS lock-in"):
        return "ELSS"
    if "becomes long-term" in r or r.startswith("Switches on"):
        return "LT"
    return None


def _merge_monthly(trs: list[dict]) -> list[dict]:
    """Collapse runs of single-SIP-instalment tranches into one rolling schedule entry."""
    out: list[dict] = []
    run: list[dict] = []

    def flush():
        if len(run) >= 3:
            m = dict(run[0])
            for k in ("units", "current_value", "projected_value", "gain", "exit_load", "est_tax",
                      "exemption_used", "lots"):
                m[k] = sum(t[k] for t in run)
            m["buckets"] = sorted({b for t in run for b in t["buckets"]})
            m["end_date"] = run[-1]["date"]
            m["schedule"] = [dict(date=t["date"], units=t["units"], current_value=t["current_value"]) for t in run]
            what = ("each instalment's 3-year ELSS lock-in ends" if _kind(run[0]) == "ELSS" else
                    "each SIP instalment completes 12 months (long-term, no exit load)")
            m["reasons"] = [f"Rolling switch from {run[0]['date']} to {run[-1]['date']}: switch as {what}."]
            out.append(m)
        else:
            out.extend(run)
        run.clear()

    for tr in trs:
        k = _kind(tr)
        if run and k is not None and (_kind(run[-1]) == k or {k, _kind(run[-1])} == {"LT"}):
            run.append(tr)
        else:
            flush()
            if k is not None:
                run.append(tr)
            else:
                out.append(tr)
    flush()
    return out
