from datetime import date

import pytest

from app import config as C
from app.aa import mock_data
from app.aa.normalizer import load_scheme_master, normalise
from app.engine import tax as T
from app.engine.finance import fy_start_year, long_term_date, xirr
from app.engine.lots import build_lots
from app.engine.switch_strategy import SwitchPlanner
from app.models import (AssetClass, Benefit, ClientProfile, Holding, Lot, Plan, Policy,
                        PolicyType, Scheme, Transaction)

TODAY = date(2026, 12, 3)
S = load_scheme_master()


def scheme(**kw) -> Scheme:
    base = dict(isin="X", amfi_code="1", name="Test Fund", amc="A", category="Flexi Cap",
                asset_class=AssetClass.EQUITY, plan=Plan.REGULAR, ter=0.017, direct_isin="XD")
    base.update(kw)
    return Scheme(**base)


def direct_of(s: Scheme, ter=0.006) -> Scheme:
    return s.model_copy(update=dict(isin="XD", plan=Plan.DIRECT, ter=ter, direct_isin=None))


def holding(s: Scheme, lots: list[tuple[date, float, float]], nav: float) -> Holding:
    h = Holding(folio="F1", isin=s.isin, scheme=s, units=sum(u for _, u, _ in lots), nav=nav, nav_date=TODAY)
    h.lots = [Lot(purchase_date=d, units=u, cost_nav=c) for d, u, c in lots]
    return h


# ---------------- finance / tax ----------------
def test_fy_and_long_term_dates():
    assert fy_start_year(date(2027, 3, 31)) == 2026
    assert fy_start_year(date(2027, 4, 1)) == 2027
    assert long_term_date(date(2025, 1, 10), 12) == date(2026, 1, 11)


def test_xirr_simple():
    r = xirr([(date(2020, 1, 1), -100), (date(2021, 1, 1), 110)])
    assert r == pytest.approx(0.10, abs=1e-3)


def test_classification_rules():
    eq = scheme()
    lot = Lot(purchase_date=date(2025, 12, 1), units=1, cost_nav=10)
    assert T.classify(eq, lot, date(2026, 12, 1)) == T.EQ_ST     # exactly 12 months: not "more than"
    assert T.classify(eq, lot, date(2026, 12, 2)) == T.EQ_LT
    debt = scheme(asset_class=AssetClass.DEBT)
    new_debt = Lot(purchase_date=date(2023, 4, 1), units=1, cost_nav=10)
    old_debt = Lot(purchase_date=date(2023, 3, 31), units=1, cost_nav=10)
    assert T.classify(debt, new_debt, date(2030, 1, 1)) == T.SLAB  # specified MF: always slab
    assert T.classify(debt, old_debt, date(2026, 1, 1)) == T.OTHER_LT
    hyb = scheme(asset_class=AssetClass.HYBRID)
    assert T.classify(hyb, new_debt, date(2025, 3, 1)) == T.SLAB
    assert T.classify(hyb, new_debt, date(2025, 4, 2)) == T.OTHER_LT


def test_grandfathering():
    s = scheme(nav_2018_01_31=50)
    lot = Lot(purchase_date=date(2016, 1, 1), units=1, cost_nav=30)
    assert T.cost_basis(s, lot, 80) == 50          # FMV step-up
    assert T.cost_basis(s, lot, 40) == 40          # capped at sale price
    assert T.cost_basis(s, Lot(purchase_date=date(2019, 1, 1), units=1, cost_nav=30), 80) == 30


def test_fy_tax_setoff_and_exemption():
    # LT loss offsets LT gain only; ST loss can offset anything; exemption after set-off.
    res = T.compute_fy_tax(2026, [(T.EQ_LT, 300_000), (T.EQ_LT, -50_000), (T.EQ_ST, -20_000),
                                  (T.SLAB, 10_000)], slab_rate=0.30)
    # ST loss goes to SLAB first (30% > 20%): 10k absorbed, 10k left -> LT
    assert res.taxable[T.SLAB] == 0
    assert res.exemption_used == 125_000
    expected_lt = 300_000 - 50_000 - 10_000 - 125_000
    assert res.taxable[T.EQ_LT] == pytest.approx(expected_lt)
    assert res.tax == pytest.approx(expected_lt * 0.125 * 1.04)


# ---------------- lots ----------------
def test_fifo_lots_and_gap_warning():
    s = scheme()
    h = Holding(folio="F", isin="X", scheme=s, units=15, nav=20, nav_date=TODAY, transactions=[
        Transaction(txn_date=date(2020, 1, 1), txn_type="BUY", units=10, nav=10, amount=100),
        Transaction(txn_date=date(2021, 1, 1), txn_type="BUY", units=10, nav=12, amount=120),
        Transaction(txn_date=date(2022, 1, 1), txn_type="SELL", units=5, nav=15, amount=75)])
    lots, w = build_lots(h)
    assert [(l.purchase_date.year, l.units) for l in lots] == [(2020, 5), (2021, 10)]
    assert not w
    h.units = 20
    lots, w = build_lots(h)
    assert len(w) == 1 and "no purchase history" in w[0]


# ---------------- switch planner ----------------
def plan_one(h: Holding, s: Scheme, d: Scheme, **client):
    planner = SwitchPlanner(ClientProfile(**client), {s.isin: s, d.isin: d}, TODAY)
    return planner.plan_holding(h)


def test_small_ltcg_switch_now_within_exemption():
    s = scheme(); d = direct_of(s)
    h = holding(s, [(date(2022, 1, 1), 1000, 50)], nav=100)   # 50k gain
    p = plan_one(h, s, d)
    dec = p.decisions[0]
    assert dec.switch_date == TODAY and dec.est_tax == 0 and dec.exemption_used == pytest.approx(50_000)


def test_short_term_lot_with_exit_load_waits():
    s = scheme(exit_load_days=365, exit_load_pct=0.01); d = direct_of(s)
    h = holding(s, [(date(2026, 9, 1), 5000, 90)], nav=100)
    dec = plan_one(h, s, d).decisions[0]
    assert dec.switch_date == date(2027, 9, 2)       # long-term and exit-load free
    assert dec.bucket == T.EQ_LT and dec.exit_load == 0


def test_loss_lot_switches_now():
    s = scheme(); d = direct_of(s)
    h = holding(s, [(date(2025, 1, 1), 1000, 120)], nav=100)
    dec = plan_one(h, s, d).decisions[0]
    assert dec.switch_date == TODAY and dec.projected_gain < 0


def test_elss_lock_in_respected():
    s = scheme(lock_in_years=3, category="ELSS"); d = direct_of(s)
    h = holding(s, [(date(2024, 6, 10), 100, 80)], nav=100)
    dec = plan_one(h, s, d).decisions[0]
    assert dec.switch_date >= date(2027, 6, 10)


def test_fifo_dates_non_decreasing():
    s = scheme(exit_load_days=365, exit_load_pct=0.01); d = direct_of(s)
    lots = [(date(2023, m, 5), 100, 60 + m) for m in range(1, 13)] + [(date(2026, m, 5), 100, 95) for m in range(6, 12)]
    h = holding(s, lots, nav=100)
    dates = [x.switch_date for x in plan_one(h, s, d).decisions if x.switch_date]
    assert dates == sorted(dates)


def test_legacy_debt_kept_to_preserve_ltcg_treatment():
    s = scheme(asset_class=AssetClass.DEBT, ter=0.0105, category="Short Duration"); d = direct_of(s, ter=0.0035)
    h = holding(s, [(date(2022, 6, 20), 10_000, 30)], nav=38)
    dec = plan_one(h, s, d, slab_rate=0.30).decisions[0]
    assert dec.switch_date is None and "slab" in dec.reason


def test_exemption_shared_across_holdings():
    s1 = scheme(isin="A", direct_isin="AD"); d1 = direct_of(s1).model_copy(update=dict(isin="AD"))
    s2 = scheme(isin="B", direct_isin="BD"); d2 = direct_of(s2).model_copy(update=dict(isin="BD"))
    h1 = holding(s1, [(date(2020, 1, 1), 1000, 20)], nav=100)
    h2 = holding(s2, [(date(2020, 1, 1), 1000, 20)], nav=100)
    planner = SwitchPlanner(ClientProfile(), {x.isin: x for x in (s1, s2, d1, d2)}, TODAY)
    out = planner.plan([h1, h2])
    cur = fy_start_year(TODAY)
    used_now = sum(t["exemption_used"] for h in out["holdings"] for t in h["tranches"]
                   if t["date"] and fy_start_year(date.fromisoformat(t["date"])) == cur)
    assert used_now <= C.EQUITY_LTCG_EXEMPTION + 1


def test_demo_portfolio_plan_end_to_end():
    data = normalise(mock_data.all_fi_data(), S, TODAY)
    out = SwitchPlanner(ClientProfile(), S, TODAY).plan(data["holdings"])
    assert out["annual_ter_saving"] > 40_000
    assert out["horizon_benefit"] > 0
    names = {h["scheme"]: h for h in out["holdings"]}
    assert "Horizon Nifty 50 Index Fund - Direct Growth" not in names      # already direct
    assert names["Beacon Flexi Cap Fund - Regular Growth"]["sip_action"]
    for fy in out["fy_summary"]:
        assert fy["exemption_used"] <= C.EQUITY_LTCG_EXEMPTION


# ---------------- insurance ----------------
from app.engine import illustration as I
from app.engine.insurance import analyse_traditional, review_insurance, tax_status

CLIENT = ClientProfile(age=40, annual_income=2_400_000, dependents=2, liabilities=4_000_000)


def labh_official() -> Policy:
    # LIC Jeevan Labh brochure (UIN 512N304V03) illustration: SA 2L, 25/16, premium 10,025, SRB @8% = 30/1000
    return Policy(policy_number="X", insurer="LIC", plan_name="LIC's Jeevan Labh", policy_type=PolicyType.ENDOWMENT,
                  start_date=date(2025, 1, 1), maturity_date=date(2050, 1, 1), premium_paying_term_years=16,
                  annual_premium=10_025, sum_assured=200_000, premiums_paid=1,
                  product_code="LIC-JEEVAN-LABH", bonus_rate=30)


OFFICIAL_SV = {1: 2328, 2: 6015, 3: 13276, 4: 23751, 5: 29728, 6: 35734, 7: 41779, 8: 49330, 9: 57223,
               10: 65656, 11: 75499, 12: 88267, 13: 102477, 14: 118311, 15: 135892, 16: 155430, 17: 170056,
               18: 186032, 19: 203472, 20: 222592, 21: 243522, 22: 266463, 23: 291694, 24: 319438}


def test_illustration_matches_lic_filed_benefit_illustration(monkeypatch):
    market = dict(I.library()["market"], gsec_10y=0.0683)   # filing used ~7.33% (G-sec + 50 bps)
    monkeypatch.setitem(I.library(), "market", market)
    pr = I.Projector(labh_official(), I.product("LIC-JEEVAN-LABH")).with_today(date(2025, 6, 1))
    ill = pr.illustration()
    for year, official in OFFICIAL_SV.items():
        assert ill[year - 1]["surrender_value"] == pytest.approx(official, rel=0.02), year
    assert ill[9]["vested_bonus"] == pytest.approx(60_000)


def test_lic_gsv_factor_formula_matches_tables():
    assert I.lic_gsv_factor(8, 20) == pytest.approx(0.525)      # New Endowment, term 20
    assert I.lic_gsv_factor(8, 16) == pytest.approx(0.5375)     # Jeevan Labh 16(10)
    assert I.lic_gsv_factor(10, 25) == pytest.approx(0.553, abs=1e-3)
    assert I.lic_gsv_factor(24, 25) == 0.90 and I.lic_gsv_factor(3, 25) == 0.35
    assert I.bonus_gsv_factor(15) == pytest.approx(0.1703)


def test_product_matching_and_regimes():
    p = labh_official().model_copy(update=dict(product_code=None, plan_number="836", start_date=date(2019, 3, 1)))
    prod, how = I.match_product(p)
    assert prod["code"] == "LIC-JEEVAN-LABH" and "836" in how
    assert I.Projector(p, prod).regime == "LEGACY_2013"
    assert I.Projector(labh_official(), prod).regime == "REG_2024"


def test_money_back_paid_up_rule():
    p = Policy(policy_number="M", insurer="LIC", plan_name="LIC's New Money Back Plan - 20 years", plan_number="920",
               policy_type=PolicyType.MONEY_BACK, start_date=date(2021, 6, 15), maturity_date=date(2041, 6, 15),
               premium_paying_term_years=15, annual_premium=12_700, sum_assured=200_000, premiums_paid=6)
    prod, _ = I.match_product(p)
    pr = I.Projector(p, prod, "base").with_today(TODAY)
    flows = pr.paid_up_flows(TODAY, 6)
    vb = pr.vested_bonus(TODAY, pr.in_force_years(TODAY, 6))
    # ((40% SA + 60% SA of survival benefits) x 6/15) - 20% SA already paid + vested bonus
    assert flows[0][1] == pytest.approx(200_000 * 6 / 15 - 40_000 + vb)


def _policy(**kw) -> Policy:
    base = dict(policy_number="P", insurer="Life Insurance Corporation of India", plan_name="LIC's Jeevan Labh",
                plan_number="936", policy_type=PolicyType.ENDOWMENT, start_date=date(2023, 3, 1),
                maturity_date=date(2048, 3, 1), premium_paying_term_years=16, annual_premium=50_000,
                sum_assured=1_000_000, premiums_paid=4)
    base.update(kw)
    return Policy(**base)


def test_young_policy_exit_and_old_policy_continue():
    young = analyse_traditional(_policy(), CLIENT, [_policy()], TODAY, cover_total=2e7)
    assert young["verdict"] in ("EXIT", "BORDERLINE") and young["recommendation"] != "CONTINUE"
    old = _policy(start_date=date(2012, 3, 1), maturity_date=date(2037, 3, 1), premiums_paid=15, plan_number="836")
    res = analyse_traditional(old, CLIENT, [old], TODAY, cover_total=2e7)
    assert res["recommendation"] == "CONTINUE"
    assert res["return_on_remaining"] > res["lifetime_return"]     # sunk cost ignored


def test_surrender_quote_overrides_estimate():
    p = _policy(start_date=date(2016, 3, 1), maturity_date=date(2041, 3, 1), premiums_paid=11)
    est = analyse_traditional(p, CLIENT, [p], TODAY, cover_total=2e7)
    q = p.model_copy(update=dict(surrender_value=est["surrender_value"] * 1.6))
    res = analyse_traditional(q, CLIENT, [q], TODAY, cover_total=2e7)
    assert res["surrender_value"] == pytest.approx(est["surrender_value"] * 1.6)
    assert not res["surrender_value_is_estimate"]
    assert res["return_on_remaining"] < est["return_on_remaining"]   # costlier to stay when exit pays more


def test_tax_status_rules():
    assert tax_status(_policy(), [_policy()])["exempt"]
    high = _policy(annual_premium=150_000)                           # 15% of SA
    assert not tax_status(high, [high])["exempt"]
    big = [_policy(policy_number=str(i), start_date=date(2023, 6, 1), annual_premium=300_000,
                   sum_assured=6_000_000) for i in range(2)]         # aggregate 6L > 5L
    assert not tax_status(big[0], big)["exempt"]


def test_household_review_demo():
    data = normalise(mock_data.all_fi_data(), S, TODAY)
    out = review_insurance(data["policies"], CLIENT, TODAY)
    by = {p["plan_name"]: p for p in out["policies"]}
    assert by["iSecure Term Plan"]["verdict"] == "KEEP"
    assert by["LIC's New Jeevan Anand"]["verdict"] == "EXIT"
    assert by["LIC's New Endowment Plan"]["recommendation"] == "CONTINUE"
    assert out["savings_premium"] > 300_000 and out["exits"] >= 2
    assert out["timeline"][0]["verdict"] == "DO_FIRST"               # buy term cover before exiting


def test_returns_view_xirr_and_gain_split():
    from app.engine.returns import fund_returns, portfolio_returns
    from app.aa.mock_client import MockAAClient
    from app.aa.base import ConsentRequest
    aa = MockAAClient()
    st = aa.approve(aa.create_consent(ConsentRequest(customer_vua="1@aa")).handle, True)
    d = normalise(aa.fetch(st.consent_id), load_scheme_master(), date(2026, 12, 3))
    r = portfolio_returns(d["holdings"], ClientProfile(), date(2026, 12, 3))
    assert abs(r["value"] - sum(f["value"] for f in r["funds"])) < 1
    assert 0.05 < r["xirr"] < 0.25
    u = r["unrealised"]
    # gains split ST/LT plus losses must equal total unrealised gain (before grandfathering uplift)
    assert u["st_gain"] + u["lt_gain"] - u["st_loss"] - u["lt_loss"] <= r["gain"] + 1
    assert r["realised_by_fy"] and r["ltcg_exemption_left"] == C.EQUITY_LTCG_EXEMPTION
    loser = next(f for f in r["funds"] if f["gain"] < 0)
    assert loser["unrealised"]["lt_loss"] > 0 and loser["xirr"] < 0
    # Simple check: one buy of 100 → 121 after exactly two years ≈ 10% XIRR
    h = d["holdings"][0].model_copy(deep=True)
    h.transactions = [Transaction(txn_date=date(2024, 12, 3), txn_type="BUY", units=1, nav=100, amount=100)]
    h.units, h.nav = 1, 121
    h.lots, _ = build_lots(h)
    assert abs(fund_returns(h, date(2026, 12, 3))["xirr"] - 0.10) < 0.002
