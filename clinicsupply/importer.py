"""CSV import and export of lots."""
import csv
import os
from dataclasses import dataclass

from .db import add_lot, load_lots
from .errors import CseError

COLUMNS = ["name", "lot", "expiry", "qty", "shelf", "cold", "unit"]
_YES = {"yes", "y", "true", "1"}
_NO = {"no", "n", "false", "0", ""}


@dataclass
class ImportResult:
    loaded: int
    errors: list  # (line number, message)


def parse_cold(value):
    v = (value or "").strip().lower()
    if v in _YES:
        return True
    if v in _NO:
        return False
    raise CseError("CSE011", f"The cold value '{value}' must be yes or no.")


def import_csv(conn, path, today, confirm_far=False):
    """Load good rows. Report bad rows with their line number. Other rows still load."""
    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError:
        raise CseError("CSE014", f"Cannot open the file {path}.")
    loaded, errors = 0, []
    with f:
        try:
            reader = csv.DictReader(f)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            reader.fieldnames = header
            missing = [c for c in COLUMNS if c not in header]
            if missing:
                raise CseError("CSE014", "The file has no column named: " + ", ".join(missing)
                               + ". The columns are: " + ",".join(COLUMNS) + ".")
            for row in reader:
                line = reader.line_num
                cells = {c: (row.get(c) or "").strip() for c in COLUMNS}
                if not any(cells.values()):
                    continue
                try:
                    add_lot(conn, cells["name"], cells["expiry"], cells["qty"], today,
                            lot=cells["lot"], shelf=cells["shelf"],
                            cold=parse_cold(cells["cold"]), unit=cells["unit"],
                            confirm_far=confirm_far)
                    loaded += 1
                except CseError as e:
                    errors.append((line, str(e)))
        except (csv.Error, UnicodeDecodeError):
            raise CseError("CSE014", f"The file {path} is not a readable CSV file.")
    return ImportResult(loaded, errors)


def export_csv(conn, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "lots.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for l in load_lots(conn):
            w.writerow([l.name, l.lot_code, l.expiry.isoformat() if l.expiry else "none",
                        l.qty, l.shelf, "yes" if l.cold else "no", l.unit])
    return path
