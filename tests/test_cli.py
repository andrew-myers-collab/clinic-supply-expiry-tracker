import os
import unittest

from clinicsupply import db
from support import run, temp_dir

COLUMNS = {
    "items": ["item_id", "name", "unit"],
    "lots": ["lot_id", "item_id", "lot_code", "expiry_date", "received_date", "qty", "shelf", "cold"],
    "moves": ["move_id", "ts", "lot_id", "delta", "kind", "reason"],
}


class SchemaTests(unittest.TestCase):
    def test_no_patient_data_columns(self):
        c = db.connect(":memory:")
        tables = [r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        self.assertEqual(sorted(tables), sorted(COLUMNS))
        for table, want in COLUMNS.items():
            got = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
            self.assertEqual(got, want)
            for name in got:
                for banned in ("patient", "visit", "dob", "birth", "phone", "address"):
                    self.assertNotIn(banned, name)


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = temp_dir()
        self.path = os.path.join(self._tmp.name, "t.db")
        self.base = ["--db", self.path, "--today", "2026-06-01"]

    def tearDown(self):
        self._tmp.cleanup()

    def go(self, *argv):
        return run(self.base + list(argv))

    def test_add_use_and_stock(self):
        code, out, _ = self.go("add", "gauze", "--lot", "G123", "--expiry", "2027-02-28",
                               "--qty", "40", "--shelf", "B2")
        self.assertEqual(code, 0)
        self.go("add", "gauze", "--lot", "G101", "--expiry", "2026-06", "--qty", "5")
        code, out, _ = self.go("use", "gauze", "--qty", "8")
        self.assertEqual(code, 0)
        self.assertIn("Took 5 from lot G101", out)
        self.assertIn("Took 3 from lot G123", out)
        code, out, _ = self.go("stock")
        self.assertIn("gauze: 37 each, 1 lot", out)
        self.assertIn("Check: the move log matches", out)

    def test_use_skips_expired_and_short_exits_1(self):
        self.go("add", "Saline", "--lot", "S77", "--expiry", "2026-05-20", "--qty", "25")
        self.go("add", "Saline", "--lot", "S78", "--expiry", "2027-01-01", "--qty", "2")
        code, out, _ = self.go("use", "Saline", "--qty", "3")
        self.assertEqual(code, 1)
        self.assertIn("CSE001: 1 lot is expired and was not used.", out)
        self.assertIn("CSE002", out)
        code, out, _ = self.go("use", "Saline", "--qty", "2")
        self.assertEqual(code, 0)
        self.assertNotIn("S77", out.replace("CSE001", ""))

    def test_usage_errors_exit_2(self):
        for argv in (["add", "x", "--expiry", "2027-02-30", "--qty", "1"],   # CSE004
                     ["add", "x", "--expiry", "2027-02-28", "--qty", "0"],   # CSE005
                     ["add", "x", "--expiry", "2099-01-01", "--qty", "1"],   # CSE006
                     ["use", "nothing", "--qty", "1"],                       # unknown item
                     ["discard", "--lot-id", "99"],                          # unknown lot
                     ["expiring", "--windows", "a,b"],
                     ["nonsense"]):
            with self.subTest(argv=argv):
                code, _, _ = self.go(*argv)
                self.assertEqual(code, 2)
        code, _, _ = self.go("add", "x", "--expiry", "2099-01-01", "--qty", "1", "--confirm-far")
        self.assertEqual(code, 0)

    def test_expired_report_exit_codes(self):
        self.go("add", "Gauze", "--expiry", "2027-02-28", "--qty", "4")
        self.assertEqual(self.go("expired")[0], 0)
        self.go("add", "Saline", "--expiry", "2026-05-20", "--qty", "4")
        code, out, _ = self.go("expired")
        self.assertEqual(code, 1)
        self.assertIn("expired 12 days ago", out)

    def test_export_then_import(self):
        self.go("add", "Gauze pads", "--lot", "G1", "--expiry", "2027-02-28", "--qty", "4",
                "--shelf", "B2", "--cold", "--unit", "box")
        out_dir = os.path.join(self._tmp.name, "out")
        self.assertEqual(self.go("export", "--out", out_dir)[0], 0)
        other = ["--db", os.path.join(self._tmp.name, "other.db"), "--today", "2026-06-01"]
        code, out, _ = run(other + ["import", os.path.join(out_dir, "lots.csv")])
        self.assertEqual(code, 0)
        _, out, _ = run(other + ["stock"])
        self.assertIn("Gauze pads: 4 box, 1 lot", out)
        self.assertIn("COLD", out)

    def test_demo_output(self):
        code, out, _ = run(["demo"])
        self.assertEqual(code, 0)
        for want in ("Clinic supplies, today Jun 01, 2026", "EXPIRED", "TODAY", "SOON30",
                     "expired 12 days ago", "USE FIRST", "29 days left",
                     "This list shows dates only. A supply lead decides what to do with each item."):
            self.assertIn(want, out)
        self.assertIn("Line ", out)  # the bad import row
        self.assertNotIn("safe", out.lower())  # the tool never says an item is safe


if __name__ == "__main__":
    unittest.main()
