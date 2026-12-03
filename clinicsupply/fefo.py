"""First-expired-first-out order and the plan for taking stock."""
from dataclasses import dataclass
from datetime import date

from .dates import is_expired


def fefo_key(lot):
    """Expiry (no expiry last), received date, lot code, lot id."""
    return (lot.expiry is None, lot.expiry or date.max, lot.received, lot.lot_code, lot.lot_id)


def sort_fefo(lots):
    return sorted((l for l in lots if l.qty > 0), key=fefo_key)


@dataclass
class UsePlan:
    taken: list          # (lot, quantity) pairs
    expired_skipped: int  # expired lots with stock that were not used
    usable: int          # stock in lots that are not expired
    short: bool


def plan_use(lots, qty, today):
    ordered = sort_fefo(lots)
    expired = [l for l in ordered if is_expired(l.expiry, today)]
    usable = [l for l in ordered if not is_expired(l.expiry, today)]
    total = sum(l.qty for l in usable)
    if total < qty:
        return UsePlan([], len(expired), total, True)
    taken, need = [], qty
    for lot in usable:
        if need == 0:
            break
        n = min(need, lot.qty)
        taken.append((lot, n))
        need -= n
    return UsePlan(taken, len(expired), total, False)
