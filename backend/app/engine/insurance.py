"""Life-insurance review focused on getting clients out of poor savings policies.

For every traditional (endowment / money-back / guaranteed) policy we rebuild the
benefit illustration from the product's published terms (see illustration.py) and
compare every realistic exit route against continuing:

  * SURRENDER_NOW         take the surrender value today
  * SURRENDER_AT_DUE      don't pay the next premium; surrender on its due date
                          (one more year of bonus vests and the GSV factor may step up)
  * PAID_UP_NOW           stop premiums, keep the reduced paid-up benefits
  * PAY_K_THEN_SURRENDER / PAY_K_THEN_PAID_UP
                          pay k more premiums first (when a surrender-value step-up
                          or a survival benefit makes that worthwhile)
  * CONTINUE              pay everything to maturity

Each route is a dated cash-flow stream. Money not paid as premium — or received early —
is assumed invested at the client's post-tax alternative return, so routes are ranked by
NPV at that rate. Money already paid is sunk and never enters the comparison.

The decision is re-run with low and high future bonus scenarios; if the answer changes,
the policy is flagged BORDERLINE and the client is asked for the insurer's quote.
"""
from __future__ import annotations

from datetime import date, timedelta

from .. import config as C
from ..models import ClientProfile, Policy, PolicyType, RiskProfile
from .finance import add_years, fv, xirr, years_between
from .illustration import Projector, library, match_product

TRADITIONAL = {PolicyType.ENDOWMENT, PolicyType.MONEY_BACK, PolicyType.WHOLE_LIFE, PolicyType.PENSION}
PPF_RATE = 0.071
ALT_RETURN = {RiskProfile.CONSERVATIVE: 0.071, RiskProfile.MODERATE: 0.085, RiskProfile.AGGRESSIVE: 0.10}
ALT_LABEL = {RiskProfile.CONSERVATIVE: "PPF / high-quality debt",
             RiskProfile.MODERATE: "a balanced mix of Direct mutual funds",
             RiskProfile.AGGRESSIVE: "Direct equity mutual funds"}
EXIT_THRESHOLD_MIN = 10_000
EXIT_THRESHOLD_PCT = 0.03
MAX_EXTRA_PREMIUMS = 5
DISCONTINUANCE_FUND_RETURN = 0.04
MF_TER_DIRECT = 0.006

ACTION_TEXT = {
    "SURRENDER_NOW": "Surrender now",
    "SURRENDER_AT_DUE": "Stop paying, surrender on due date",
    "PAID_UP_NOW": "Stop paying, keep paid-up",
    "PAY_K_THEN_SURRENDER": "Pay {k} more, then surrender",
    "PAY_K_THEN_PAID_UP": "Pay {k} more, then make paid-up",
    "CONTINUE": "Keep paying",
    "STOP_PREMIUMS": "Stop premiums, move to MFs",
}


# ---- cover & tax helpers ----------------------------------------------------------
def cover_multiple(age: int) -> int:
    return 15 if age < 40 else 12 if age < 50 else 8 if age < 60 else 4


def cover_need(client: ClientProfile) -> float:
    if client.dependents == 0 and client.liabilities == 0:
        return 0.0
    return client.annual_income * cover_multiple(client.age) + client.liabilities


def term_premium(age: int, cover: float) -> float:
    table = C.TERM_PREMIUM_PER_CRORE
    if age <= table[0][0]:
        per = table[0][1]
    elif age >= table[-1][0]:
        per = table[-1][1]
    else:
        per = next(p0 + (p1 - p0) * (age - a0) / (a1 - a0)
                   for (a0, p0), (a1, p1) in zip(table, table[1:]) if a0 <= age <= a1)
    return per * cover / 1e7


def tax_status(p: Policy, all_policies: list[Policy]) -> dict:
    """Maturity/surrender exempt? (s.10(10D) of 1961 Act; Schedule II of the 2025 Act)."""
    reasons = []
    limit = C.PREMIUM_TO_SA_LIMIT_POST_2012 if p.start_date >= C.POLICY_2012_CUTOFF else C.PREMIUM_TO_SA_LIMIT_PRE_2012
    exempt = True
    if p.sum_assured and p.annual_premium > limit * p.sum_assured + 1:
        exempt = False
        reasons.append(f"Premium exceeds {limit:.0%} of sum assured.")
    if p.policy_type == PolicyType.ULIP and p.start_date >= C.ULIP_AGG_PREMIUM_CUTOFF_DATE:
        agg = sum(x.annual_premium for x in all_policies
                  if x.policy_type == PolicyType.ULIP and x.start_date >= C.ULIP_AGG_PREMIUM_CUTOFF_DATE)
        if agg > C.ULIP_AGG_PREMIUM_LIMIT:
            exempt = False
            reasons.append(f"ULIP premiums ₹{agg:,.0f}/yr exceed ₹2.5L (issued after 1-Feb-2021).")
    if p.policy_type in TRADITIONAL and p.start_date >= C.NON_ULIP_AGG_PREMIUM_CUTOFF_DATE:
        agg = sum(x.annual_premium for x in all_policies
                  if x.policy_type in TRADITIONAL and x.start_date >= C.NON_ULIP_AGG_PREMIUM_CUTOFF_DATE)
        if agg > C.NON_ULIP_AGG_PREMIUM_LIMIT:
            exempt = False
            reasons.append(f"Premiums ₹{agg:,.0f}/yr on post-Apr-2023 policies exceed ₹5L: gains taxable at slab.")
    if exempt:
        reasons.append("Payouts are tax-free.")
    return dict(exempt=exempt, reasons=reasons)


def sec80c_reversal(p: Policy, client: ClientProfile, today: date) -> float:
    if client.tax_regime.value != "OLD":
        return 0.0
    yrs = C.SEC80C_REVERSAL_YEARS_ULIP if p.policy_type == PolicyType.ULIP else C.SEC80C_REVERSAL_YEARS_TRADITIONAL
    if years_between(p.start_date, today) >= yrs:
        return 0.0
    return min(p.annual_premium, 150_000) * p.premiums_paid * client.slab_rate * (1 + C.HEALTH_EDU_CESS)


def npv(flows, rate: float, today: date) -> float:
    return sum(a / (1 + rate) ** years_between(today, d) for d, a, *_ in flows)


def alt_return(client: ClientProfile) -> float:
    return ALT_RETURN[client.risk_profile]


# ---- traditional policies ----------------------------------------------------------
class _Strategy:
    def __init__(self, code: str, k: int, exit_date: date | None, flows: list, label: str):
        self.code, self.k, self.exit_date, self.flows, self.label = code, k, exit_date, flows, label
        self.npv = 0.0

    @property
    def family(self) -> str:
        if self.code == "CONTINUE":
            return "CONTINUE"
        return "PAID_UP" if "PAID_UP" in self.code else "SURRENDER"


def _strategies(pr: Projector, p: Policy, today: date, sv_scale: float) -> list[_Strategy]:
    n = p.premiums_paid
    P = p.annual_premium
    out: list[_Strategy] = []

    def sb_before(end: date) -> list:
        return [(pr.year_end(y), a, f"survival benefit (yr {y})") for y, a in pr.survival_schedule()
                if today <= pr.year_end(y) <= end]

    out.append(_Strategy("CONTINUE", pr.ppt - n, None, pr.continue_flows(today, n), ACTION_TEXT["CONTINUE"]))
    if n >= pr.min_years_for_value:
        sv = p.surrender_value if (p.surrender_value and not p.surrender_value_is_estimate) \
            else pr.surrender_value(today, n) * sv_scale
        out.append(_Strategy("SURRENDER_NOW", 0, today, [(today, sv - p.loan_outstanding, "surrender value")],
                             ACTION_TEXT["SURRENDER_NOW"]))
        out.append(_Strategy("PAID_UP_NOW", 0, today, pr.paid_up_flows(today, n), ACTION_TEXT["PAID_UP_NOW"]))
    if n < pr.ppt:
        due = pr.premium_due(n + 1)
        if n >= pr.min_years_for_value and due > today:
            sv = pr.surrender_value(due, n) * sv_scale
            out.append(_Strategy("SURRENDER_AT_DUE", 0, due,
                                 sb_before(due) + [(due, sv - p.loan_outstanding, "surrender value")],
                                 ACTION_TEXT["SURRENDER_AT_DUE"]))
        for k in range(1, min(MAX_EXTRA_PREMIUMS, pr.ppt - n - 1) + 1):
            j = n + k
            if j < pr.min_years_for_value:
                continue
            exit_d = pr.premium_due(j + 1)
            prem = [(pr.premium_due(i), -P, "premium") for i in range(n + 1, j + 1) if pr.premium_due(i) >= today]
            sv = pr.surrender_value(exit_d, j) * sv_scale
            out.append(_Strategy("PAY_K_THEN_SURRENDER", k, exit_d,
                                 prem + sb_before(exit_d) + [(exit_d, sv - p.loan_outstanding, "surrender value")],
                                 ACTION_TEXT["PAY_K_THEN_SURRENDER"].format(k=k)))
            out.append(_Strategy("PAY_K_THEN_PAID_UP", k, exit_d,
                                 prem + sb_before(exit_d) + pr.paid_up_flows(exit_d, j),
                                 ACTION_TEXT["PAY_K_THEN_PAID_UP"].format(k=k)))
    return out


def _value(strats: list[_Strategy], p: Policy, pr: Projector, client: ClientProfile, today: date,
           alt: float, tax: dict, need_cover: float, cover_total: float, clawback: float) -> None:
    lost_cover_cost_rate = term_premium(client.age, 1e7) / 1e7
    for s in strats:
        flows = list(s.flows)
        if not tax["exempt"]:
            gain = sum(a for _, a, *_ in flows) - p.annual_premium * p.premiums_paid
            if gain > 0:
                flows.append((max(d for d, *_ in flows), -gain * client.slab_rate * (1 + C.HEALTH_EDU_CESS), "tax"))
        if s.code != "CONTINUE":
            if s.exit_date and s.exit_date - today < timedelta(days=400) and clawback:
                flows.append((s.exit_date, -clawback, "80C clawback"))
            # Replace cover the family still needs, from the exit date to maturity.
            pu_death = p.sum_assured * (p.premiums_paid + s.k) / pr.ppt if s.family == "PAID_UP" else 0.0
            lost = max(p.sum_assured - pu_death, 0)
            shortfall = max(0.0, need_cover - (cover_total - lost))
            replace = min(lost, shortfall)
            if replace > 0:
                yrs = int(years_between(s.exit_date or today, p.maturity_date))
                prem = replace * lost_cover_cost_rate
                flows += [(add_years(s.exit_date or today, i), -prem, "term cover") for i in range(yrs)]
        s.npv = npv(flows, alt, today)


def _pu_total(flows) -> float:
    return sum(a for _, a, l in flows if l.startswith("paid-up"))


def _pick(strats: list[_Strategy], premiums_at_stake: float) -> tuple[_Strategy, _Strategy]:
    cont = next(s for s in strats if s.code == "CONTINUE")
    best = max(strats, key=lambda s: s.npv)
    threshold = max(EXIT_THRESHOLD_MIN, EXIT_THRESHOLD_PCT * premiums_at_stake)
    if best is not cont and best.npv - cont.npv < threshold:
        best = cont
    return best, cont


def analyse_traditional(p: Policy, client: ClientProfile, all_policies: list[Policy], today: date,
                        cover_total: float) -> dict:
    prod, how = match_product(p)
    alt = alt_return(client)
    tax = tax_status(p, all_policies)
    clawback = sec80c_reversal(p, client, today)
    need = cover_need(client)
    n = p.premiums_paid
    base = Projector(p, prod, "base").with_today(today)

    sv_est = base.surrender_value(today, n)
    quote = p.surrender_value if (p.surrender_value and not p.surrender_value_is_estimate) else None
    sv_scale = max(0.5, min(2.0, quote / sv_est)) if quote and sv_est else 1.0

    results = {}
    for sc in ("low", "base", "high"):
        pr = Projector(p, prod, sc).with_today(today)
        strats = _strategies(pr, p, today, sv_scale)
        _value(strats, p, pr, client, today, alt, tax, need, cover_total, clawback)
        remaining = p.annual_premium * max(pr.ppt - n, 0)
        best, cont = _pick(strats, remaining)
        results[sc] = (pr, strats, best, cont)

    pr, strats, best, cont = results["base"]
    families = {sc: results[sc][2].family for sc in results}
    borderline = len(set(families.values())) > 1

    cont_flows = cont.flows
    sv_today = quote or sv_est * sv_scale
    ror = xirr([(today, -sv_today)] + [(d, a) for d, a, *_ in cont_flows]) if sv_today > 0 else None
    pu_now = next((s for s in strats if s.code == "PAID_UP_NOW"), None)
    pu_ror = xirr([(today, -sv_today)] + [(d, a) for d, a, *_ in pu_now.flows]) if pu_now and pu_now.flows and sv_today > 0 else None
    past = [(pr.premium_due(k), -p.annual_premium) for k in range(1, n + 1)]
    past += [(pr.year_end(y), a) for y, a in pr.survival_schedule() if pr.year_end(y) < today]
    lifetime = xirr(past + [(d, a) for d, a, *_ in cont_flows])

    maturity = {sc: sum(a for _, a, l in results[sc][3].flows if l == "maturity") for sc in results}
    vb_now = base.vested_bonus(today, base.in_force_years(today, n))
    gain = best.npv - cont.npv

    # ---- explain ---------------------------------------------------------------------
    why = []
    if ror is not None:
        why.append(f"Every rupee you still put in earns about {ror:.1%} a year (tax-free) if you keep paying — "
                   f"versus about {alt:.1%} after tax from {ALT_LABEL[client.risk_profile]}.")
    if lifetime is not None:
        why.append(f"As sold, this policy returns about {lifetime:.1%} a year over its full life.")
    if best.family == "PAID_UP" and pu_ror is not None:
        why.append(f"Keeping it paid-up grows your surrender value at {pu_ror:.1%} a year tax-free — better than cashing out.")
    if best.code in ("SURRENDER_AT_DUE", "PAY_K_THEN_SURRENDER", "PAY_K_THEN_PAID_UP"):
        why.append(f"Waiting until {best.exit_date:%d %b %Y} lets another year's bonus vest and lifts the surrender value.")
    if best.code == "CONTINUE" and ror is not None and ror >= alt:
        why.append("You are past the expensive early years — the remaining premiums now earn a fair return.")

    action = best.code
    when = "" if best.code.endswith("_NOW") or not best.exit_date else f" on {best.exit_date:%d %b %Y}"
    if best.code == "CONTINUE":
        headline, verdict = "Keep paying", "KEEP"
    elif best.family == "PAID_UP":
        headline = ("Stop paying now — keep it paid-up" if best.code == "PAID_UP_NOW" else
                    f"Pay {best.k} more, then stop (paid-up){when}")
        verdict = "EXIT"
    else:
        headline = ("Surrender now" if best.code == "SURRENDER_NOW" else
                    f"Don't pay the next premium — surrender{when}" if best.code == "SURRENDER_AT_DUE" else
                    f"Pay {best.k} more, then surrender{when}")
        verdict = "EXIT"
    if borderline:
        verdict = "BORDERLINE"

    steps = []
    if best.code != "CONTINUE":
        if best.k:
            steps.append(f"Pay the next {best.k} premium{'s' if best.k > 1 else ''} (₹{p.annual_premium:,.0f} each).")
        if best.family == "SURRENDER":
            when = "now" if best.code == "SURRENDER_NOW" else f"on {best.exit_date:%d %b %Y}"
            sv_at = next(a for _, a, l in best.flows if l == "surrender value")
            steps.append(f"Surrender {when}: expect ≈ ₹{sv_at:,.0f} (ask {p.insurer} for a written quote).")
            steps.append(f"Invest it, and redirect ₹{p.annual_premium / 12:,.0f}/month (the premium) into a SIP.")
        else:
            when = "from today" if best.code == "PAID_UP_NOW" else f"from {best.exit_date:%d %b %Y}"
            pu = _pu_total(best.flows)
            last = max(d for d, _, l in best.flows if l.startswith("paid-up"))
            steps.append(f"Stop premiums {when}; the policy becomes paid-up and still pays ≈ ₹{pu:,.0f} "
                         f"(final payout {last:%b %Y}).")
            steps.append(f"Redirect ₹{p.annual_premium / 12:,.0f}/month into a SIP.")

    data_needed = []
    if not quote:
        data_needed.append("Surrender value quote (LIC customer portal → Policy status → Loan/Surrender quote, or branch)")
    if not p.accrued_bonus and prod["kind"] != "NONPAR_GUARANTEED":
        data_needed.append("Vested bonus from the latest bonus statement")
    if how.startswith("generic"):
        data_needed.append("Plan name / table number (to match the exact product terms)")
    if prod["kind"] == "NONPAR_GUARANTEED" and not p.future_benefits:
        data_needed.append("Guaranteed benefit schedule from the policy document")

    warnings = []
    if best.code != "CONTINUE":
        warnings.append("Get the surrender/paid-up quote in writing before acting; never stop a policy before any replacement term cover is in force.")
        if p.riders:
            warnings.append(f"Riders will end: {', '.join(p.riders)}.")
        if client.age >= 50:
            warnings.append("Age 50+: check term-cover availability and price before giving up life cover.")
    if clawback:
        warnings.append(f"Exiting within 2 years reverses earlier 80C deductions (≈ ₹{clawback:,.0f} tax).")
    if borderline:
        warnings.append("Borderline: the best move depends on future bonus declarations — the insurer's own illustration/quote should decide it.")
    if prod.get("fab_unknown"):
        warnings.append("Final additional bonus not published for this plan — taken as nil.")

    def strat_out(s: _Strategy) -> dict:
        cash_now = sum(a for d, a, *_ in s.flows if a > 0 and d <= today + timedelta(days=31))
        more = -sum(a for _, a, l in s.flows if l == "premium")
        receive = sum(a for _, a, *_ in s.flows if a > 0)
        return dict(code=s.code, label=s.label, k=s.k, exit_date=s.exit_date.isoformat() if s.exit_date else None,
                    npv=s.npv, vs_continue=s.npv - cont.npv, premiums_to_pay=more, total_received=receive,
                    cash_now=cash_now)

    # keep the best of each family (+ continue) for display
    shown: dict[str, _Strategy] = {}
    for s in sorted(strats, key=lambda x: -x.npv):
        key = "CONTINUE" if s.code == "CONTINUE" else ("NOW_" + s.family if s.code.endswith("_NOW") else "LATER_" + s.family)
        shown.setdefault(key, s)

    ill = pr.illustration()
    return dict(
        policy_number=p.policy_number, insurer=p.insurer, plan_name=p.plan_name, policy_type=p.policy_type.value,
        product=dict(code=prod["code"], name=prod["name"], matched_by=how, regime=pr.regime,
                     bonus_range=[results["low"][0].srb_rate(), results["high"][0].srb_rate()],
                     bonus_base=base.srb_rate(), sources=[library()["sources"][k] for k in prod.get("sources", [])]),
        sum_assured=p.sum_assured, annual_premium=p.annual_premium, premiums_paid=n,
        premiums_remaining=max(pr.ppt - n, 0), future_premiums=p.annual_premium * max(pr.ppt - n, 0),
        start_date=p.start_date.isoformat(), maturity_date=p.maturity_date.isoformat(),
        years_to_maturity=round(years_between(today, p.maturity_date), 1),
        paid_so_far=p.annual_premium * n, vested_bonus=vb_now, vested_bonus_is_estimate=not p.accrued_bonus,
        surrender_value=sv_today, surrender_value_is_estimate=quote is None,
        paid_up_value=_pu_total(pu_now.flows) if pu_now else None,
        maturity_value=maturity, return_on_remaining=ror, paid_up_return=pu_ror, lifetime_return=lifetime,
        alt_return=alt, alt_label=ALT_LABEL[client.risk_profile], ppf_rate=PPF_RATE,
        verdict=verdict, recommendation=action, headline=headline, why=why, steps=steps,
        gain_vs_continue=gain, scenario_actions=families,
        exit_date=best.exit_date.isoformat() if best.exit_date else None,
        strategies=[strat_out(s) for s in sorted(shown.values(), key=lambda x: -x.npv)],
        illustration=ill, tax=tax, warnings=warnings, data_needed=data_needed,
    )


# ---- ULIP & term -------------------------------------------------------------------
def analyse_ulip(p: Policy, client: ClientProfile, all_policies: list[Policy], today: date, cover_total: float) -> dict:
    T = p.maturity_date
    yrs = years_between(today, T)
    r = C.DEFAULT_EXPECTED_RETURN["EQUITY"]
    charges = p.annual_charges_pct if p.annual_charges_pct is not None else 0.025
    fund = p.fund_value or 0.0
    tax = tax_status(p, all_policies)
    lock_end = add_years(p.start_date, C.ULIP_LOCK_IN_YEARS)
    prem_dates = []
    d = p.next_premium_date or add_years(p.start_date, p.premiums_paid)
    while d < T and len(prem_dates) + p.premiums_paid < p.premium_paying_term_years:
        if d >= today:
            prem_dates.append(d)
        d = add_years(d, 1)
    g_u, g_m = r - charges, r - MF_TER_DIRECT
    end_u = fv(fund, g_u, yrs) + sum(fv(p.annual_premium, g_u, years_between(x, T)) for x in prem_dates)
    paid = p.annual_premium * (p.premiums_paid + len(prem_dates))
    w_cont = end_u - (0 if tax["exempt"] else max(0, end_u - paid) * C.EQUITY_LTCG_RATE * 1.04)
    start, start_t = (fv(fund, DISCONTINUANCE_FUND_RETURN, years_between(today, lock_end)), lock_end) \
        if today < lock_end else (fund, today)
    end_m = fv(start, g_m, years_between(start_t, T)) + sum(fv(p.annual_premium, g_m, years_between(x, T)) for x in prem_dates)
    w_stop = end_m - max(0, end_m - start - p.annual_premium * len(prem_dates)) * C.EQUITY_LTCG_RATE * 1.04
    gain = (w_stop - w_cont) / (1 + alt_return(client)) ** yrs
    exit_ = gain > max(EXIT_THRESHOLD_MIN, EXIT_THRESHOLD_PCT * p.annual_premium * len(prem_dates))
    return dict(
        policy_number=p.policy_number, insurer=p.insurer, plan_name=p.plan_name, policy_type="ULIP",
        sum_assured=p.sum_assured, annual_premium=p.annual_premium, premiums_paid=p.premiums_paid,
        premiums_remaining=len(prem_dates), future_premiums=p.annual_premium * len(prem_dates),
        start_date=p.start_date.isoformat(), maturity_date=T.isoformat(), years_to_maturity=round(yrs, 1),
        paid_so_far=p.annual_premium * p.premiums_paid, surrender_value=fund, fund_value=fund,
        annual_charges_pct=charges, in_lock_in=today < lock_end, lock_in_ends=lock_end.isoformat(),
        verdict="EXIT" if exit_ else "KEEP", recommendation="STOP_PREMIUMS" if exit_ else "CONTINUE",
        headline="Stop premiums — move to Direct MFs" if exit_ else "Keep paying",
        why=[f"ULIP charges ≈{charges:.1%} a year vs ≈{MF_TER_DIRECT:.1%} for a Direct index/flexi-cap fund.",
             "ULIP maturity is tax-free here; MF gains are taxed at 12.5% — this is already counted."
             if tax["exempt"] else "ULIP gains are taxable here, so the tax advantage is gone."],
        steps=([f"Stop premiums; {'money stays in the discontinuance fund until ' + lock_end.strftime('%d %b %Y') if today < lock_end else 'withdraw the fund value'}.",
                f"Start a SIP of ₹{p.annual_premium / 12:,.0f}/month in a Direct fund."] if exit_ else []),
        gain_vs_continue=gain, tax=tax, warnings=[], data_needed=([] if p.fund_value else ["Current fund value statement"]),
        strategies=[dict(code="CONTINUE", label="Keep paying", npv=w_cont / (1 + alt_return(client)) ** yrs, vs_continue=0),
                    dict(code="STOP_PREMIUMS", label="Stop premiums, move to MFs", npv=w_stop / (1 + alt_return(client)) ** yrs,
                         vs_continue=gain)],
    )


def analyse_term(p: Policy, client: ClientProfile) -> dict:
    need = cover_need(client)
    return dict(policy_number=p.policy_number, insurer=p.insurer, plan_name=p.plan_name, policy_type="TERM",
                sum_assured=p.sum_assured, annual_premium=p.annual_premium, premiums_paid=p.premiums_paid,
                start_date=p.start_date.isoformat(), maturity_date=p.maturity_date.isoformat(),
                verdict="KEEP", recommendation="CONTINUE", headline="Keep — this is your real protection",
                why=["Pure term cover is the cheapest way to protect your family." if need else
                     "No dependents or loans recorded — check whether you still need this cover."],
                steps=[], gain_vs_continue=0.0, warnings=[], data_needed=[], strategies=[])


# ---- household ---------------------------------------------------------------------
def review_insurance(policies: list[Policy], client: ClientProfile, today: date) -> dict:
    live = [p for p in policies if p.maturity_date > today]
    cover_total = client.existing_term_cover + sum(p.sum_assured for p in live)
    need = cover_need(client)
    results = []
    for p in live:
        if p.policy_type == PolicyType.TERM:
            results.append(analyse_term(p, client))
        elif p.policy_type == PolicyType.ULIP:
            results.append(analyse_ulip(p, client, live, today, cover_total))
        else:
            results.append(analyse_traditional(p, client, live, today, cover_total))

    savings = [r for r in results if r["policy_type"] != "TERM"]
    exits = [r for r in savings if r["recommendation"] not in ("CONTINUE",)]
    alt = alt_return(client)
    latest = max((date.fromisoformat(r["maturity_date"]) for r in savings), default=today)
    horizon = years_between(today, latest)
    cash_now = sum(r["surrender_value"] for r in exits if r["recommendation"] == "SURRENDER_NOW")
    freed = sum(r["annual_premium"] for r in exits)
    savings_premium = sum(r["annual_premium"] for r in savings if r.get("premiums_remaining"))
    extra = sum(r["gain_vs_continue"] for r in exits) * (1 + alt) ** horizon

    # Cover after exits: keep the family protected.
    exited_sa = sum(r["sum_assured"] for r in exits)
    gap_after = max(0.0, need - (cover_total - exited_sa))
    term_cost = term_premium(client.age, gap_after) if gap_after else 0.0

    order = {"EXIT": 0, "BORDERLINE": 1, "KEEP": 2}
    plan = sorted(results, key=lambda r: (order[r["verdict"]], -r["gain_vs_continue"]))
    timeline = []
    for r in plan:
        if r["recommendation"] == "CONTINUE":
            continue
        when = r.get("exit_date") or today.isoformat()
        timeline.append(dict(date=when, policy=r["plan_name"], policy_number=r["policy_number"],
                             action=r["headline"], verdict=r["verdict"]))
    if gap_after:
        timeline.insert(0, dict(date=today.isoformat(), policy="New term plan", policy_number=None,
                                action=f"Buy ≈ ₹{gap_after / 1e5:,.0f} lakh term cover first", verdict="DO_FIRST"))
    timeline.sort(key=lambda t: t["date"])

    return dict(
        cover_need=need, cover_total=cover_total, cover_gap=max(0.0, need - cover_total),
        savings_policies=len(savings), savings_premium=savings_premium,
        premium_share_of_income=savings_premium / client.annual_income if client.annual_income else None,
        exits=len(exits), cash_released_now=cash_now, premiums_freed=freed,
        sip_suggested=max(0.0, (freed - term_cost) / 12), term_cover_needed=gap_after, term_premium=term_cost,
        extra_wealth=extra, extra_wealth_by=latest.isoformat(), alt_return=alt, alt_label=ALT_LABEL[client.risk_profile],
        timeline=timeline, policies=plan,
        bonus_note="Bonus rates: LIC 2024-25 declarations from two published compilations (they differ by up to "
                   "₹9 per ₹1,000); verify against LIC's valuation circular. Surrender values rebuilt from policy "
                   "documents; Jeevan Labh model matches LIC's filed illustration within 2% in every year.",
        note="Money already paid is sunk — each recommendation compares only what happens from today.",
    )
