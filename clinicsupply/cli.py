"""Command line. Exit codes: 0 ok, 1 expired stock found or a use was short, 2 usage error."""
import argparse
import sys
from datetime import date

from . import db, importer, reports
from .dates import DEFAULT_WINDOWS, fmt_date, fmt_long, parse_date
from .errors import CseError


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"Usage problem: {message}\nFor help, add --help.\n")


def _name(words):
    return " ".join(words)


def _windows(text):
    try:
        w = sorted({int(x) for x in text.split(",")})
        if not w or w[0] <= 0:
            raise ValueError
        return tuple(w)
    except ValueError:
        raise CseError("CSE005", f"The windows '{text}' must be whole numbers like 30,60,90.")


def build_parser():
    p = _Parser(prog="clinicsupply",
                description="Track supply lots and expiry dates. This tool tracks dates only.")
    p.add_argument("--db", default="clinicsupply.db", help="database file")
    p.add_argument("--today", default=None, help="pretend today is this date (YYYY-MM-DD)")
    sub = p.add_subparsers(dest="command", required=True, parser_class=_Parser)

    def cmd(name, help_):
        s = sub.add_parser(name, help=help_)
        s.add_argument("--db", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        s.add_argument("--today", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        return s

    cmd("init", "create the database")
    s = cmd("add", "record a lot that arrived")
    s.add_argument("name", nargs="+")
    s.add_argument("--expiry", required=True, help="YYYY-MM-DD, YYYY-MM, or none")
    s.add_argument("--qty", required=True)
    s.add_argument("--lot", default="")
    s.add_argument("--shelf", default="")
    s.add_argument("--cold", action="store_true", help="refrigerated (information only)")
    s.add_argument("--unit", default="")
    s.add_argument("--confirm-far", action="store_true", help="accept an expiry over 15 years away")
    s = cmd("use", "take stock, first-expired-first-out")
    s.add_argument("name", nargs="+")
    s.add_argument("--qty", required=True)
    s = cmd("discard", "remove a whole lot")
    s.add_argument("--lot-id", required=True, type=int)
    s.add_argument("--reason", default="")
    s = cmd("expiring", "expired, then expiring soon")
    s.add_argument("--windows", default="30,60,90")
    cmd("expired", "expired lots only")
    s = cmd("use-first", "which lot to use first, by shelf")
    s.add_argument("--shelf", default=None)
    cmd("stock", "total quantity per item")
    s = cmd("import", "load lots from a CSV file")
    s.add_argument("file")
    s.add_argument("--confirm-far", action="store_true")
    s = cmd("export", "write lots.csv")
    s.add_argument("--out", required=True)
    cmd("demo", "run the demo with synthetic data")
    return p


def _print(lines):
    for line in lines:
        print(line)


def _check_report(conn, today, windows, only_expired=False):
    lots = db.load_lots(conn)
    print(f"Clinic supplies, today {fmt_long(today)}")
    lines, expired = reports.expiring_lines(lots, today, windows, only_expired)
    _print(lines)
    print(reports.CLOSING)
    return 1 if expired else 0


def run(args, conn, today):
    c = args.command
    if c == "init":
        print(f"The database is ready: {args.db}")
    elif c == "add":
        r = db.add_lot(conn, _name(args.name), args.expiry, args.qty, today, lot=args.lot,
                       shelf=args.shelf, cold=args.cold, unit=args.unit,
                       confirm_far=args.confirm_far)
        verb = "Added to the existing lot" if r.merged else "Added a new lot"
        print(f"{verb}: {args.qty} of {_name(args.name)}. Lot id {r.lot_id}.")
        if r.already_expired:
            print("Note: this lot is already expired.")
    elif c == "use":
        plan = db.use_stock(conn, _name(args.name), args.qty, today)
        if plan.expired_skipped:
            n = plan.expired_skipped
            print(f"CSE001: {n} {'lot is' if n == 1 else 'lots are'} expired "
                  "and " + ("was" if n == 1 else "were") + " not used.")
        if plan.short:
            print(f"CSE002: Not enough stock that is in date. You asked for {args.qty}. "
                  f"There are {plan.usable}. Nothing was taken.")
            return 1
        for lot, n in plan.taken:
            exp = fmt_date(lot.expiry, today)
            print(f"Took {n} from lot {lot.lot_code or '-'} (id {lot.lot_id}, {exp}, "
                  f"shelf {lot.shelf or '-'}).")
    elif c == "discard":
        lot, reason = db.discard_lot(conn, args.lot_id, args.reason, today)
        print(f"Discarded {lot.qty} of {lot.name}, lot {lot.lot_code or '-'}. Reason: {reason}.")
    elif c in ("expiring", "expired"):
        windows = _windows(args.windows) if c == "expiring" else DEFAULT_WINDOWS
        return _check_report(conn, today, windows, only_expired=(c == "expired"))
    elif c == "use-first":
        print(f"Use-first list, today {fmt_long(today)}")
        _print(reports.use_first_lines(db.load_lots(conn), today, args.shelf))
    elif c == "stock":
        lots = db.load_lots(conn, include_empty=True)
        _print(reports.stock_lines(lots, today))
        moves, qty, bad = db.totals(conn)
        print(f"Total in stock: {qty}.")
        if moves != qty or bad:
            print("CSE010: The move log does not match the lot quantities.")
            return 1
        print("Check: the move log matches the lot quantities.")
    elif c == "import":
        res = importer.import_csv(conn, args.file, today, args.confirm_far)
        print(f"Loaded {res.loaded} {'row' if res.loaded == 1 else 'rows'}.")
        for line, msg in res.errors:
            print(f"Line {line}: {msg}")
        if res.errors:
            print(f"{len(res.errors)} {'row was' if len(res.errors) == 1 else 'rows were'} "
                  "skipped. Fix them and import again.")
            return 1
    elif c == "export":
        print(f"Wrote {importer.export_csv(conn, args.out)}")
    return 0


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    try:
        if args.command == "demo":
            from .demo import run_demo
            return run_demo()
        today = parse_date(args.today) if args.today else date.today()
        conn = db.connect(args.db)
        try:
            return run(args, conn, today)
        finally:
            conn.close()
    except CseError as e:
        print(e, file=sys.stderr)
        return e.exit_code
    except OSError as e:
        print(f"CSE014: Cannot use the file: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
