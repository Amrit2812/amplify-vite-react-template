"""Build open tax lots from AA transaction history using FIFO (as RTAs do)."""
from __future__ import annotations

from ..models import Holding, Lot

BUY_TYPES = {"BUY", "SIP", "SWITCH_IN", "PURCHASE", "DIVIDEND_REINVEST"}
SELL_TYPES = {"SELL", "SWITCH_OUT", "REDEMPTION", "SWP", "STP_OUT"}
UNIT_TOLERANCE = 0.01


def build_lots(holding: Holding) -> tuple[list[Lot], list[str]]:
    """Return open FIFO lots and any data-quality warnings."""
    warnings: list[str] = []
    lots: list[Lot] = []
    for t in sorted(holding.transactions, key=lambda x: x.txn_date):
        kind = t.txn_type.upper()
        if kind in BUY_TYPES:
            lots.append(Lot(purchase_date=t.txn_date, units=t.units, cost_nav=t.nav))
        elif kind in SELL_TYPES:
            remaining = t.units
            while remaining > 1e-9 and lots:
                head = lots[0]
                take = min(head.units, remaining)
                head.units -= take
                remaining -= take
                if head.units <= 1e-9:
                    lots.pop(0)
            if remaining > UNIT_TOLERANCE:
                warnings.append(
                    f"{holding.scheme.name}: redemption on {t.txn_date} exceeds known units "
                    f"by {remaining:.3f}; transaction history is incomplete."
                )
    known = sum(l.units for l in lots)
    gap = holding.units - known
    if gap > UNIT_TOLERANCE:
        # AA history may not reach back to the first purchase. Keep the units but make
        # the unknown cost explicit so the advisor can request a CAS / cost statement.
        earliest = min((l.purchase_date for l in lots), default=holding.nav_date)
        lots.insert(0, Lot(purchase_date=earliest, units=gap, cost_nav=holding.nav))
        warnings.append(
            f"{holding.scheme.name} (folio {holding.folio}): {gap:.3f} units have no purchase "
            "history in the AA feed. Cost assumed = current NAV (zero gain). Obtain a CAS / "
            "capital-gains statement from the RTA before acting."
        )
    elif gap < -UNIT_TOLERANCE:
        warnings.append(
            f"{holding.scheme.name}: transactions imply {known:.3f} units but closing balance "
            f"is {holding.units:.3f}. Lots trimmed FIFO to match."
        )
        excess = -gap
        while excess > 1e-9 and lots:
            take = min(lots[0].units, excess)
            lots[0].units -= take
            excess -= take
            if lots[0].units <= 1e-9:
                lots.pop(0)
    return lots, warnings
