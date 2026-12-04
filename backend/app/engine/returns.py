"""Returns and capital-gains view of the MF portfolio.

* XIRR per fund and for the whole portfolio, from AA transaction history + today's value.
* Unrealised gains split into short-term / long-term (as they would be taxed if sold today),
  with losses kept separate because they can be booked to offset gains.
* Realised gains (FIFO, as the RTA matches redemptions) by financial year.
"""
from __future__ import annotations

from datetime import date

from .. import config as C
from ..models import ClientProfile, Holding, Lot
from .finance import fy_label, fy_start_year, xirr
from .lots import BUY_TYPES, SELL_TYPES
from .tax import EQ_LT, EQ_ST, LONG_TERM, OTHER_LT, classify, cost_basis, long_term_from, rate_for

BUCKET_LABEL = {EQ_ST: "Equity short-term", EQ_LT: "Equity long-term",
                OTHER_LT: "Other long-term", "SLAB": "Taxed at slab rate"}


def _realised(h: Holding) -> list[dict]:
    """Replay transactions FIFO and record the gain on every redemption."""
    lots: list[Lot] = []
    out = []
    for t in sorted(h.transactions, key=lambda x: x.txn_date):
        kind = t.txn_type.upper()
        if kind in BUY_TYPES:
            lots.append(Lot(purchase_date=t.txn_date, units=t.units, cost_nav=t.nav))
        elif kind in SELL_TYPES:
            remaining = t.units
            while remaining > 1e-9 and lots:
                head = lots[0]
                take = min(head.units, remaining)
                part = Lot(purchase_date=head.purchase_date, units=take, cost_nav=head.cost_nav)
                bucket = classify(h.scheme, part, t.txn_date)
                gain = take * (t.nav - cost_basis(h.scheme, part, t.nav))
                out.append(dict(date=t.txn_date, fy=fy_start_year(t.txn_date), bucket=bucket, gain=gain,
                                proceeds=take * t.nav))
                head.units -= take
                remaining -= take
                if head.units <= 1e-9:
                    lots.pop(0)
    return out


def _flows(h: Holding) -> list[tuple[date, float]]:
    f = []
    for t in h.transactions:
        kind = t.txn_type.upper()
        if kind in BUY_TYPES:
            f.append((t.txn_date, -abs(t.amount)))
        elif kind in SELL_TYPES:
            f.append((t.txn_date, abs(t.amount)))
    return f


def fund_returns(h: Holding, as_of: date) -> dict:
    value = h.value
    invested = sum(l.cost for l in h.lots)                       # cost of units still held
    paid_in = sum(-a for _, a in _flows(h) if a < 0)
    withdrawn = sum(a for _, a in _flows(h) if a > 0)
    flows = _flows(h) + [(as_of, value)]
    st_gain = lt_gain = st_loss = lt_loss = 0.0
    next_lt = None
    for lot in h.lots:
        g = lot.units * (h.nav - cost_basis(h.scheme, lot, h.nav))
        is_lt = classify(h.scheme, lot, as_of) in LONG_TERM
        if g >= 0:
            if is_lt:
                lt_gain += g
            else:
                st_gain += g
                ltd = long_term_from(h.scheme, lot)
                if ltd and ltd > as_of and (next_lt is None or ltd < next_lt[0]):
                    next_lt = (ltd, g)
        else:
            if is_lt:
                lt_loss += -g
            else:
                st_loss += -g
    realised = _realised(h)
    first = min((t.txn_date for t in h.transactions), default=None)
    return dict(
        folio=h.folio, isin=h.isin, scheme=h.scheme.name, category=h.scheme.category,
        asset_class=h.scheme.asset_class.value, plan=h.scheme.plan.value,
        value=value, invested=invested, paid_in=paid_in, withdrawn=withdrawn,
        gain=value - invested, abs_return=(value / invested - 1) if invested else None,
        xirr=xirr(flows) if len(flows) > 1 else None,
        since=first.isoformat() if first else None,
        unrealised=dict(st_gain=st_gain, lt_gain=lt_gain, st_loss=st_loss, lt_loss=lt_loss),
        next_long_term=dict(date=next_lt[0].isoformat(), gain=next_lt[1]) if next_lt else None,
        realised=[dict(r, date=r["date"].isoformat(), fy=fy_label(r["fy"])) for r in realised],
        sip_active=h.sip_active, sip_amount=h.sip_amount,
    )


def portfolio_returns(holdings: list[Holding], client: ClientProfile, as_of: date) -> dict:
    funds = [fund_returns(h, as_of) for h in holdings]
    all_flows = [f for h in holdings for f in _flows(h)] + [(as_of, sum(h.value for h in holdings))]
    value = sum(f["value"] for f in funds)
    invested = sum(f["invested"] for f in funds)
    u = {k: sum(f["unrealised"][k] for f in funds) for k in ("st_gain", "lt_gain", "st_loss", "lt_loss")}

    this_fy = fy_label(fy_start_year(as_of))
    realised_fy: dict[str, dict[str, float]] = {}
    for f in funds:
        for r in f["realised"]:
            b = realised_fy.setdefault(r["fy"], {})
            b[r["bucket"]] = b.get(r["bucket"], 0.0) + r["gain"]
    eq_ltcg_this_fy = realised_fy.get(this_fy, {}).get(EQ_LT, 0.0) + client.realised_equity_ltcg_this_fy
    exemption_left = max(0.0, C.EQUITY_LTCG_EXEMPTION - max(0.0, eq_ltcg_this_fy))

    # Tax if everything were sold today, by bucket (losses set off within ST/LT simply).
    tax_if_sold = 0.0
    by_bucket: dict[str, float] = {}
    for h in holdings:
        for lot in h.lots:
            b = classify(h.scheme, lot, as_of)
            by_bucket[b] = by_bucket.get(b, 0.0) + lot.units * (h.nav - cost_basis(h.scheme, lot, h.nav))
    for b, g in by_bucket.items():
        taxable = max(0.0, g - (exemption_left if b == EQ_LT else 0.0))
        tax_if_sold += taxable * rate_for(b, client.slab_rate)
    tax_if_sold *= 1 + C.HEALTH_EDU_CESS

    return dict(
        as_of=as_of.isoformat(), value=value, invested=invested, gain=value - invested,
        abs_return=(value / invested - 1) if invested else None,
        xirr=xirr(all_flows),
        unrealised=u,
        unrealised_by_bucket=[dict(bucket=b, label=BUCKET_LABEL[b], gain=g) for b, g in sorted(by_bucket.items())],
        harvestable_losses=u["st_loss"] + u["lt_loss"],
        realised_by_fy=[dict(fy=fy, buckets=b, total=sum(b.values())) for fy, b in sorted(realised_fy.items())],
        realised_this_fy=sum(realised_fy.get(this_fy, {}).values()),
        this_fy=this_fy,
        ltcg_exemption_left=exemption_left,
        tax_if_sold_today=tax_if_sold,
        funds=sorted(funds, key=lambda f: -f["value"]),
    )
