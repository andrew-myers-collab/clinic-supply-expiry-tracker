import os
import unittest
from datetime import date

from clinicsupply import db, reports
from support import TODAY, add, new_db, run, temp_dir


def lines_for(conn, **kw):
    return reports.expiring_lines(db.load_lots(conn), TODAY, **kw)[0]


def mixed_db():
    c = new_db()
    add(c, "Saline", "2026-05-20", lot="S77", shelf="F1")       # expired 12 days
    add(c, "Swabs", "2026-06-01", lot="A9", shelf="B1")         # today
    add(c, "Gauze", "2026-06-30", lot="G1", shelf="B2")         # 29 days
    add(c, "Gloves", "2026-07-31", lot="GL1", shelf="A1")       # 60 days
    add(c, "Needles", "2026-08-30", lot="PN1", shelf="C1")      # 90 days
    add(c, "Masks", "2027-01-01", lot="FM1", shelf="A1")        # not listed
    return c


class ReportTests(unittest.TestCase):
    def test_group_order(self):
        labels = [l.split()[0] for l in lines_for(mixed_db())]
        self.assertEqual(labels, ["EXPIRED", "TODAY", "SOON30", "SOON60", "SOON90"])

    def test_row_sort(self):
        c = new_db()
        add(c, "Beta", "2026-06-20", lot="B1")
        add(c, "Alpha", "2026-06-20", lot="Z1")
        add(c, "Alpha", "2026-06-20", lot="A1")
        add(c, "Zed", "2026-06-10", lot="Q1")
        rows = [(l.split()[1], l.split(" lot ")[1].split()[0]) for l in lines_for(c)]
        self.assertEqual(rows, [("Zed", "Q1"), ("Alpha", "A1"), ("Alpha", "Z1"), ("Beta", "B1")])

    def test_days_left_text(self):
        text = "\n".join(lines_for(mixed_db()))
        for want in ["expired 12 days ago", "expires today", "29 days left", "60 days left"]:
            self.assertIn(want, text)

    def test_cold_tag(self):
        c = new_db()
        add(c, "Test kits", "2026-06-10", lot="K1", cold=True)
        add(c, "Gauze", "2026-06-11", lot="G1")
        k, g = lines_for(c)
        self.assertTrue(k.endswith("COLD"))
        self.assertNotIn("COLD", g)

    def test_use_first_marks(self):
        c = new_db()
        add(c, "Gauze", "2026-06-30", lot="G101", shelf="B2")
        add(c, "Gauze", "2027-02-28", lot="G123", shelf="B2")
        add(c, "Gauze", "2026-04-01", lot="OLD", shelf="B2")  # expired, not compared
        rows = reports.use_first_lines(db.load_lots(c), TODAY)
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0].startswith("USE FIRST") and "G101" in rows[0])
        self.assertIn("USE SOON", rows[0])
        self.assertTrue(rows[1].startswith("LATER") and "G123" in rows[1])
        self.assertNotIn("USE SOON", rows[1])

    def test_single_lot_items_left_out(self):
        c = new_db()
        add(c, "Gauze", "2026-06-30", lot="G1")
        add(c, "Saline", "2026-05-01", lot="S1")   # one expired lot
        add(c, "Saline", "2027-05-01", lot="S2")   # one lot in date: nothing to compare
        rows = reports.use_first_lines(db.load_lots(c), TODAY)
        self.assertEqual(len(rows), 1)
        self.assertIn("No item", rows[0])

    def test_shelf_sort_keeps_fefo_inside_item(self):
        c = new_db()
        add(c, "Gauze", "2026-07-01", lot="G1", shelf="C1")   # first to use, on shelf C1
        add(c, "Gauze", "2027-01-01", lot="G2", shelf="A1")
        add(c, "Masks", "2026-09-01", lot="M1", shelf="B1")
        add(c, "Masks", "2027-09-01", lot="M2", shelf="B1")
        lots = db.load_lots(c)
        rows = reports.use_first_lines(lots, TODAY)
        shelves = [r.split(" shelf ")[1].split()[0] for r in rows]
        self.assertEqual(shelves, sorted(shelves))
        self.assertEqual(shelves, ["A1", "B1", "B1", "C1"])
        self.assertTrue(rows[0].startswith("LATER"))       # G2 on A1 is later than G1
        self.assertTrue(rows[3].startswith("USE FIRST"))   # G1 is still the first to use
        only_a1 = reports.use_first_lines(lots, TODAY, shelf="a1")
        self.assertEqual(len(only_a1), 1)
        self.assertTrue(only_a1[0].startswith("LATER"))

    def test_closing_line(self):
        with temp_dir() as tmp:
            path = os.path.join(tmp, "t.db")
            c = db.connect(path)
            add(c, "Saline", "2026-05-20", lot="S77")
            c.close()
            code, out, _ = run(["--db", path, "--today", "2026-06-01", "expiring"])
        self.assertEqual(code, 1)  # expired stock found
        self.assertEqual(out.splitlines()[-1], "This list shows dates only. "
                         "A supply lead decides what to do with each item.")


if __name__ == "__main__":
    unittest.main()
