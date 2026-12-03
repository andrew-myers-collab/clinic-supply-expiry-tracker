"""SQLite storage. Every change to a lot quantity is also a row in moves."""
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

from .dates import check_far, is_expired, parse_expiry, parse_qty
from .errors import CseError
from .fefo import plan_use

SCHEMA = """
CREATE TABLE IF NOT EXISTS items(
    item_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    unit TEXT NOT NULL DEFAULT 'each');
CREATE TABLE IF NOT EXISTS lots(
    lot_id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(item_id),
    lot_code TEXT NOT NULL DEFAULT '',
    expiry_date TEXT,
    received_date TEXT NOT NULL,
    qty INTEGER NOT NULL CHECK(qty >= 0),
    shelf TEXT NOT NULL DEFAULT '',
    cold INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS moves(
    move_id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL,
    lot_id INTEGER NOT NULL REFERENCES lots(lot_id),
    delta INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('receive','use','discard','adjust')),
    reason TEXT NOT NULL DEFAULT '');
"""


@dataclass
class Lot:
    lot_id: int
    item_id: int
    name: str
    unit: str
    lot_code: str
    expiry: date | None
    received: date
    qty: int
    shelf: str
    cold: bool


def connect(path):
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def _ts(today):
    return f"{today.isoformat()}T{datetime.now():%H:%M:%S}"


def load_lots(conn, item_id=None, include_empty=False):
    sql = ("SELECT l.lot_id, l.item_id, i.name, i.unit, l.lot_code, l.expiry_date, "
           "l.received_date, l.qty, l.shelf, l.cold FROM lots l JOIN items i USING(item_id)")
    where, args = [], []
    if item_id is not None:
        where.append("l.item_id = ?")
        args.append(item_id)
    if not include_empty:
        where.append("l.qty > 0")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY l.lot_id"
    return [Lot(r[0], r[1], r[2], r[3], r[4], date.fromisoformat(r[5]) if r[5] else None,
                date.fromisoformat(r[6]), r[7], r[8], bool(r[9]))
            for r in conn.execute(sql, args)]


def find_item(conn, name):
    name = " ".join(str(name).split())
    row = conn.execute("SELECT item_id, name FROM items WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise CseError("CSE009", f"There is no item named '{name}'. Check the name with: stock")
    return row


def _apply(conn, moves, today):
    """Write moves inside the caller's transaction. Any error rolls back all of them."""
    for lot_id, delta, kind, reason in moves:
        row = conn.execute("SELECT qty FROM lots WHERE lot_id = ?", (lot_id,)).fetchone()
        if row is None:
            raise CseError("CSE007", f"There is no lot with id {lot_id}.")
        if row[0] + delta < 0:
            raise CseError("CSE013", f"Lot {lot_id} has only {row[0]} left.")
        conn.execute("INSERT INTO moves(ts, lot_id, delta, kind, reason) VALUES(?,?,?,?,?)",
                     (_ts(today), lot_id, delta, kind, reason))
        conn.execute("UPDATE lots SET qty = qty + ? WHERE lot_id = ?", (delta, lot_id))


def apply_moves(conn, moves, today):
    with conn:
        _apply(conn, moves, today)


@dataclass
class AddResult:
    lot_id: int
    merged: bool
    already_expired: bool


def add_lot(conn, name, expiry, qty, today, lot="", shelf="", cold=False, unit="",
            received=None, confirm_far=False):
    name = " ".join(str(name).split())
    if not name:
        raise CseError("CSE011", "The item name is empty.")
    q = parse_qty(qty)
    exp = parse_expiry(expiry)
    if exp is not None:
        check_far(exp, today, confirm_far)
    lot, shelf, unit = lot.strip(), shelf.strip(), unit.strip() or "each"
    received = received or today
    exp_s = exp.isoformat() if exp else None
    with conn:
        row = conn.execute("SELECT item_id FROM items WHERE name = ?", (name,)).fetchone()
        item_id = row[0] if row else conn.execute(
            "INSERT INTO items(name, unit) VALUES(?,?)", (name, unit)).lastrowid
        row = conn.execute("SELECT lot_id FROM lots WHERE item_id = ? AND lot_code = ? "
                           "AND expiry_date IS ?", (item_id, lot, exp_s)).fetchone()
        merged = row is not None
        lot_id = row[0] if merged else conn.execute(
            "INSERT INTO lots(item_id, lot_code, expiry_date, received_date, qty, shelf, cold) "
            "VALUES(?,?,?,?,0,?,?)", (item_id, lot, exp_s, received.isoformat(), shelf,
                                       int(bool(cold)))).lastrowid
        _apply(conn, [(lot_id, q, "receive", "")], today)
    return AddResult(lot_id, merged, is_expired(exp, today))


def use_stock(conn, name, qty, today):
    """Take stock first-expired-first-out. Expired lots are never used."""
    q = parse_qty(qty)
    item_id, _ = find_item(conn, name)
    plan = plan_use(load_lots(conn, item_id), q, today)
    if not plan.short:
        apply_moves(conn, [(l.lot_id, -n, "use", "") for l, n in plan.taken], today)
    return plan


def get_lot(conn, lot_id):
    for lot in load_lots(conn, include_empty=True):
        if lot.lot_id == lot_id:
            return lot
    raise CseError("CSE007", f"There is no lot with id {lot_id}.")


def discard_lot(conn, lot_id, reason, today):
    lot = get_lot(conn, lot_id)
    if lot.qty == 0:
        raise CseError("CSE008", f"Lot {lot_id} has no stock left to discard.")
    reason = (reason or "").strip()
    if not reason:
        if not is_expired(lot.expiry, today):
            raise CseError("CSE003", "Give a reason with --reason. "
                           "The reason 'expired' is only the default for an expired lot.")
        reason = "expired"
    apply_moves(conn, [(lot_id, -lot.qty, "discard", reason)], today)
    return lot, reason


def adjust_lot(conn, lot_id, delta, reason, today):
    if not isinstance(delta, int) or delta == 0:
        raise CseError("CSE005", "An adjustment must be a whole number that is not 0.")
    if not (reason or "").strip():
        raise CseError("CSE003", "Give a reason for the adjustment.")
    apply_moves(conn, [(lot_id, delta, "adjust", reason.strip())], today)


def totals(conn):
    """Return (sum of move deltas, sum of lot quantities, lots whose qty differs from moves)."""
    moves = conn.execute("SELECT COALESCE(SUM(delta), 0) FROM moves").fetchone()[0]
    lots = conn.execute("SELECT COALESCE(SUM(qty), 0) FROM lots").fetchone()[0]
    bad = conn.execute(
        "SELECT COUNT(*) FROM lots l WHERE l.qty != "
        "(SELECT COALESCE(SUM(delta), 0) FROM moves m WHERE m.lot_id = l.lot_id)").fetchone()[0]
    return moves, lots, bad
