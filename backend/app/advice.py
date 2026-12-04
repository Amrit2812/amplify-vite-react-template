"""Turns a stored client file into the engine inputs, the full report, the action plan and the fee."""
from __future__ import annotations

from datetime import date

from .aa.normalizer import normalise
from .db import Client, User
from .engine.insurance import review_insurance
from .engine.portfolio_review import review as review_portfolio
from .engine.returns import portfolio_returns
from .engine.switch_strategy import SwitchPlanner
from .models import ClientProfile, Scheme
from .settings import Settings

# Income-tax slabs (resident individual) for FY2026-27, on income after the standard deduction.
NEW_REGIME = dict(std_deduction=75_000, slabs=[(400_000, 0.0), (800_000, 0.05), (1_200_000, 0.10), (1_600_000, 0.15),
                                               (2_000_000, 0.20), (2_400_000, 0.25), (float("inf"), 0.30)])
OLD_REGIME = dict(std_deduction=50_000, slabs=[(250_000, 0.0), (500_000, 0.05), (1_000_000, 0.20), (float("inf"), 0.30)])

PROFILE_DEFAULTS = dict(name=None, dob=None, annual_income=None, income_source=None, tax_regime="NEW",
                        risk_profile=None, horizon_years=10, dependents=2, loans=[], existing_term_cover=0,
                        realised_equity_ltcg_this_fy=0)


def slab_rate(income: float, regime: str) -> float:
    r = NEW_REGIME if regime != "OLD" else OLD_REGIME
    taxable = max(0.0, income - r["std_deduction"])
    for upto, rate in r["slabs"]:
        if taxable <= upto:
            return rate
    return 0.30


def age_on(dob: str | None, today: date) -> int | None:
    if not dob:
        return None
    d = date.fromisoformat(dob)
    return today.year - d.year - ((today.month, today.day) < (d.month, d.day))


def profile_view(c: Client, today: date) -> dict:
    p = {**PROFILE_DEFAULTS, **(c.profile or {})}
    income = p["annual_income"] or 0
    p.update(age=age_on(p["dob"], today), liabilities=sum(float(l.get("outstanding") or 0) for l in p["loans"]),
             slab_rate=slab_rate(income, p["tax_regime"]), pan_masked=c.pan_masked,
             bureau_score=(c.bureau or {}).get("score"))
    return p


def engine_profile(c: Client, today: date) -> ClientProfile:
    p = profile_view(c, today)
    return ClientProfile(
        name=(p["name"] or "Client").split()[0].title(), age=p["age"] or 40,
        annual_income=p["annual_income"] or 1_500_000, slab_rate=p["slab_rate"], tax_regime=p["tax_regime"],
        risk_profile=p["risk_profile"] or "MODERATE", horizon_years=p["horizon_years"], dependents=p["dependents"],
        liabilities=p["liabilities"], existing_term_cover=p["existing_term_cover"],
        realised_equity_ltcg_this_fy=p["realised_equity_ltcg_this_fy"])


def next_step(u: User, c: Client | None) -> str:
    if not u.mobile_verified_at:
        return "mobile"
    if not c or not c.kyc:
        return "pan"
    if not (c.profile or {}).get("risk_profile"):
        return "risk"
    if not c.fi_raw:
        return "connect"
    return "done"


def load_data(c: Client, schemes: dict[str, Scheme], today: date) -> dict:
    data = normalise(c.fi_raw or [], schemes, today)
    pols = data["policies"]
    for i, pol in enumerate(pols):
        upd = (c.policy_updates or {}).get(pol.policy_number)
        if upd:
            pols[i] = pol.model_copy(update=upd)
    return data


def full_report(c: Client, schemes: dict[str, Scheme], today: date) -> dict:
    prof = engine_profile(c, today)
    data = load_data(c, schemes, today)
    holdings, policies = data["holdings"], data["policies"]
    return dict(
        client=prof.model_dump(), profile=profile_view(c, today), as_of=today.isoformat(),
        portfolio=review_portfolio(holdings, prof, schemes),
        returns=portfolio_returns(holdings, prof, today),
        switch_plan=SwitchPlanner(prof, schemes, today).plan(holdings),
        insurance=review_insurance(policies, prof, today),
        data_warnings=data["warnings"], advisor_notes=c.notes or [],
    )


def savings_base(report: dict) -> float:
    return max(0.0, (report["switch_plan"].get("horizon_benefit") or 0) + (report["insurance"].get("extra_wealth") or 0))


def fee_quote(report: dict, s: Settings) -> dict:
    base = savings_base(report)
    raw = base * s.fee_pct
    fee = min(raw, s.fee_cap) if s.fee_cap > 0 else raw
    return dict(savings_base=round(base), fee_pct=s.fee_pct, fee_cap=s.fee_cap or None,
                fee=round(fee), capped=fee < raw, terms_version=s.fee_terms_version)


def _short(name: str) -> str:
    return name.replace(" - Regular Growth", "").replace(" - Direct Growth", "")


def plan_actions(report: dict) -> list[dict]:
    """Every step the client must execute, with a stable key (used for 'mark as done')."""
    acts = []
    ins = report["insurance"]
    for t in ins.get("timeline", []):
        if t["verdict"] == "DO_FIRST":
            acts.append(dict(key="term-cover", area="Insurance", title=t["action"], date=t["date"],
                             amount=ins["term_premium"], detail="Pure term plan. Do this before stopping any policy."))
    for h in report["switch_plan"]["holdings"]:
        if h.get("sip_action"):
            acts.append(dict(key=f"sip:{h['isin']}", area="Funds", title=f"Move SIP: {_short(h['scheme'])}",
                             date=report["as_of"], detail=h["sip_action"]))
        for t in h.get("tranches", []):
            if not t.get("date"):
                continue
            acts.append(dict(key=f"switch:{h['isin']}:{t['date']}", area="Funds",
                             title=f"Switch {_short(h['scheme'])} to Direct", date=t["date"], end_date=t.get("end_date"),
                             amount=t["projected_value"],
                             detail="Switch each month as instalments turn long-term" if t.get("end_date")
                             else f"{t['units']:,.0f} units · est. tax ₹{t['est_tax']:,.0f}"))
    for p in ins.get("policies", []):
        if p.get("verdict") == "EXIT":
            acts.append(dict(key=f"policy:{p['policy_number']}", area="Insurance", title=p["headline"],
                             date=p.get("exit_date") or report["as_of"], detail=f"{p['plan_name']} · {p['insurer']}"))
    return sorted(acts, key=lambda a: (a["key"] != "term-cover", a["date"]))


POLICY_PUBLIC = ("policy_number", "insurer", "plan_name", "policy_type", "sum_assured", "annual_premium",
                 "premiums_paid", "premiums_remaining", "start_date", "maturity_date", "paid_so_far",
                 "surrender_value", "surrender_value_is_estimate", "fund_value", "product")
INS_PUBLIC = ("cover_need", "cover_total", "cover_gap", "savings_policies", "savings_premium", "premium_share_of_income",
              "exits", "premiums_freed", "extra_wealth", "extra_wealth_by", "alt_return", "alt_label", "bonus_note", "note",
              "term_cover_needed")
SWITCH_PUBLIC = ("as_of", "horizon_years", "regular_value", "annual_ter_saving", "horizon_benefit", "total_tax")


def redact(report: dict) -> dict:
    """Locked view: what we found and what it is worth — not what to do."""
    sp, ins = report["switch_plan"], report["insurance"]
    out = dict(report)
    out["switch_plan"] = {k: sp[k] for k in SWITCH_PUBLIC if k in sp} | dict(
        funds_to_switch=sum(1 for h in sp["holdings"] if any(t.get("date") for t in h.get("tranches", []))))
    out["insurance"] = {k: ins[k] for k in INS_PUBLIC if k in ins} | dict(
        policies=[{k: p[k] for k in POLICY_PUBLIC if k in p} for p in ins["policies"]])
    return out
