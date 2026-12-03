"""Reports. Each function returns text lines. Nothing here changes data."""
from .dates import DEFAULT_WINDOWS, days_left, days_text, fmt_date, is_expired, state
from .fefo import sort_fefo

CLOSING = "This list shows dates only. A supply lead decides what to do with each item."


def _table(rows):
    """Align all columns except the last one."""
    if not rows:
        return []
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]) - 1)]
    return ["  ".join([r[i].ljust(widths[i]) for i in range(len(widths))] + [r[-1]]).rstrip()
            for r in rows]


def _where(lot):
    return [f"lot {lot.lot_code or '-'}", f"shelf {lot.shelf or '-'}"]


def expiring_lines(lots, today, windows=DEFAULT_WINDOWS, only_expired=False):
    """Groups EXPIRED, TODAY, SOON<w>. Returns (lines, number of expired lots)."""
    windows = sorted(set(windows))
    order = ["EXPIRED"] if only_expired else ["EXPIRED", "TODAY"] + [f"SOON{w}" for w in windows]
    groups = {k: [] for k in order}
    for lot in lots:
        if lot.qty > 0 and lot.expiry is not None:
            s = state(lot.expiry, today, windows)
            if s in groups:
                groups[s].append(lot)
    rows = []
    for key in order:
        for lot in sorted(groups[key], key=lambda l: (l.expiry, l.name, l.lot_code)):
            text = days_text(lot.expiry, today) + ("  COLD" if lot.cold else "")
            rows.append([key, lot.name] + _where(lot) + [str(lot.qty), text])
    if not rows:
        what = "expired" if only_expired else f"expired or expiring within {windows[-1]} days"
        return [f"Nothing is {what}."], 0
    return _table(rows), len(groups["EXPIRED"])


def _expires(lot, today):
    if lot.expiry is None:
        return "no expiry"
    return f"expires {fmt_date(lot.expiry, today)} ({days_text(lot.expiry, today)})"


def _compare_sets(lots, today):
    """Per item: the non-expired lots with stock in FEFO order. Items with one lot are dropped."""
    by_item = {}
    for lot in sort_fefo(lots):
        if not is_expired(lot.expiry, today):
            by_item.setdefault(lot.name, []).append(lot)
    return {name: ls for name, ls in by_item.items() if len(ls) > 1}


def use_first_lines(lots, today, shelf=None):
    """Rows sorted by shelf, then item. FEFO order inside one item is not changed."""
    rows = []
    for name, ls in _compare_sets(lots, today).items():
        for i, lot in enumerate(ls):
            if shelf is not None and lot.shelf.casefold() != shelf.strip().casefold():
                continue
            tail = _expires(lot, today)
            if lot.expiry is not None and days_left(lot.expiry, today) <= 30:
                tail += "  USE SOON"
            if lot.cold:
                tail += "  COLD"
            rows.append((lot.shelf, name, i, ["USE FIRST" if i == 0 else "LATER", name]
                         + _where(lot) + [str(lot.qty), tail]))
    rows.sort(key=lambda r: r[:3])
    if not rows:
        where = f" on shelf {shelf}" if shelf is not None else ""
        return [f"No item{where} has more than one lot to compare."]
    return _table([r[3] for r in rows])


def use_first_summary(lots, today):
    """One line per item: which lot to use before which."""
    lines = []
    for name in sorted(_compare_sets(lots, today)):
        parts = [f"lot {l.lot_code or '-'} ({fmt_date(l.expiry, today)})"
                 for l in _compare_sets(lots, today)[name]]
        lines.append(f"USE FIRST  {name}: " + " before ".join(parts))
    return lines


def stock_lines(lots, today):
    """Total quantity and lot count per item, then each lot with its id."""
    by_item = {}
    for lot in lots:
        by_item.setdefault(lot.name, []).append(lot)
    lines = []
    for name in sorted(by_item):
        have = sort_fefo(by_item[name])
        total = sum(l.qty for l in have)
        unit = by_item[name][0].unit
        lines.append(f"{name}: {total} {unit}, {len(have)} {'lot' if len(have) == 1 else 'lots'}")
        for l in have:
            lines.append(f"  id {l.lot_id}  lot {l.lot_code or '-'}  shelf {l.shelf or '-'}  "
                         f"qty {l.qty}  {_expires(l, today)}" + ("  COLD" if l.cold else ""))
    return lines
