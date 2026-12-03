"""Demo with synthetic data for a made-up "Demo Free Clinic". Today is fixed at 2026-06-01."""
import csv
import os
import tempfile
from datetime import date

from . import db, importer, reports
from .dates import DEFAULT_WINDOWS, fmt_long

TODAY = date(2026, 6, 1)

# (item, unit, shelf, cold, [(lot, expiry, qty), ...])
ITEMS = [
    ("Gauze pads 4x4", "box", "B2", False,
     [("G101", "2026-06", 40), ("G123", "2027-02-28", 40), ("G140", "2028-01-31", 30)]),
    ("Saline flush", "each", "F1", False,
     [("S77", "2026-05-20", 25), ("S78", "2027-03-31", 30), ("S79", "2027-11-30", 30)]),
    ("Alcohol swabs", "box", "B1", False,
     [("A9", "2026-06-01", 10), ("A10", "2027-01-15", 20), ("A11", "2028-03-31", 20)]),
    ("Exam gloves M", "box", "A1", False,
     [("GM1", "2026-07-01", 12), ("GM2", "2027-06-30", 50), ("GM3", "2026-08-31", 8)]),
    ("Exam gloves L", "box", "A1", False,
     [("GL1", "2026-07-02", 10), ("GL2", "2027-05-31", 40)]),
    ("Bandage strips", "box", "B1", False,
     [("BS1", "2026-07-31", 15), ("BS2", "2028-02-29", 30), ("BS3", "2028-09-30", 30)]),
    ("Tongue depressors", "box", "B2", False,
     [("TD1", "none", 200), ("TD2", "none", 150)]),
    ("Pen needles", "box", "C1", False,
     [("PN1", "2026-08-01", 20), ("PN2", "2027-09-30", 25), ("PN3", "2028-01-31", 25)]),
    ("Rapid test kits", "kit", "F2", True,
     [("RT1", "2026-08-30", 10), ("RT2", "2027-04-30", 14), ("RT3", "2027-12-31", 14)]),
    ("Wound dressing 2x2", "box", "B2", False,
     [("WD1", "2026-05-10", 18), ("WD2", "2027-12-31", 22), ("WD3", "2028-03-31", 22)]),
    ("Sterile water", "each", "F1", False,
     [("SW1", "2026-12-15", 24), ("SW2", "2027-02-28", 24)]),
    ("Cotton balls", "bag", "B1", False,
     [("CB1", "2025-12-31", 6), ("CB2", "2028-06-30", 30), ("CB3", "2029-01-31", 30)]),
    ("Probe covers", "box", "A1", False,
     [("PC1", "2027-03-31", 100), ("PC2", "2027-03-31", 100)]),  # same expiry, see RECEIVED
    ("Elastic bandage", "each", "C1", False,
     [("EB1", "2027-08-31", 20), ("EB2", "2028-05-31", 20)]),
    ("Face masks", "box", "A1", False,
     [("FM1", "2026-09-15", 30), ("FM2", "2027-10-31", 60), ("FM3", "2028-02-29", 60)]),
]
# Lots with an older received date. They go in directly, because a CSV file has no such column.
RECEIVED = {"PC1": date(2026, 3, 1), "PC2": date(2026, 4, 15)}
BAD_ROW = ["Broken row", "X1", "2026-02-30", "5", "A1", "no", "each"]


def build(conn, csv_path):
    """Load 40 lots: most through a CSV import (with one bad row), two directly."""
    rows = []
    for name, unit, shelf, cold, lots in ITEMS:
        for code, expiry, qty in lots:
            if code in RECEIVED:
                db.add_lot(conn, name, expiry, qty, TODAY, lot=code, shelf=shelf, cold=cold,
                           unit=unit, received=RECEIVED[code])
            else:
                rows.append([name, code, expiry, qty, shelf, "yes" if cold else "no", unit])
    rows.insert(len(rows) // 2, BAD_ROW)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(importer.COLUMNS)
        w.writerows(rows)
    return importer.import_csv(conn, csv_path, TODAY)


def run_demo():
    with tempfile.TemporaryDirectory() as tmp:
        conn = db.connect(os.path.join(tmp, "demo.db"))
        try:
            res = build(conn, os.path.join(tmp, "demo_lots.csv"))
            lots = db.load_lots(conn)
            print(f"Clinic supplies, today {fmt_long(TODAY)}")
            print("Demo Free Clinic. All data is synthetic.")
            print(f"Import: {res.loaded} rows loaded, {len(res.errors)} skipped.")
            for line, msg in res.errors:
                print(f"  Line {line}: {msg}")
            print()
            lines, _ = reports.expiring_lines(lots, TODAY, DEFAULT_WINDOWS)
            for line in lines:
                print(line)
            print()
            for line in reports.use_first_summary(lots, TODAY):
                print(line)
            print(reports.CLOSING)
        finally:
            conn.close()
    return 0
