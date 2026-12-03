import os
import unittest
from datetime import date

from clinicsupply import db, importer
from support import TODAY, new_db, run, temp_dir, write_file

HEADER = "name,lot,expiry,qty,shelf,cold,unit\n"


class ImportTests(unittest.TestCase):
    def test_good_file(self):
        with temp_dir() as tmp:
            path = write_file(tmp, "in.csv", HEADER +
                              "Gauze pads 4x4,G123,2027-02-28,40,B2,no,box\n"
                              "Saline flush,S77,2026-06-10,25,F1,no,each\n"
                              "Test kits,K1,none,3,F2,yes,kit\n")
            c = new_db()
            res = importer.import_csv(c, path, TODAY)
        self.assertEqual((res.loaded, res.errors), (3, []))
        by_name = {l.name: l for l in db.load_lots(c)}
        self.assertEqual(by_name["Gauze pads 4x4"].qty, 40)
        self.assertEqual(by_name["Gauze pads 4x4"].unit, "box")
        self.assertIsNone(by_name["Test kits"].expiry)
        self.assertTrue(by_name["Test kits"].cold)
        self.assertEqual(by_name["Saline flush"].shelf, "F1")

    def test_bad_date_row_reported_and_others_load(self):
        with temp_dir() as tmp:
            path = write_file(tmp, "in.csv", HEADER +
                              "Gauze,G1,2027-02-28,40,B2,no,box\n"
                              "Saline,S1,2027-02-30,25,F1,no,each\n"
                              "Swabs,A1,2027-03-31,10,B1,no,box\n")
            c = new_db()
            res = importer.import_csv(c, path, TODAY)
            code, out, _ = run(["--db", os.path.join(tmp, "x.db"), "--today", "2026-06-01",
                                "import", path])
        self.assertEqual(res.loaded, 2)
        self.assertEqual(len(res.errors), 1)
        self.assertEqual(res.errors[0][0], 3)  # the bad row is on line 3
        self.assertIn("CSE004", res.errors[0][1])
        self.assertEqual({l.name for l in db.load_lots(c)}, {"Gauze", "Swabs"})
        self.assertEqual(code, 1)
        self.assertIn("Line 3: CSE004", out)

    def test_missing_column_exit_2(self):
        with temp_dir() as tmp:
            path = write_file(tmp, "in.csv", "name,lot,expiry,qty,shelf,cold\nGauze,G1,none,4,B2,no\n")
            code, out, err = run(["--db", os.path.join(tmp, "x.db"), "import", path])
            missing, _, _ = run(["--db", os.path.join(tmp, "x.db"), "import",
                                 os.path.join(tmp, "nope.csv")])
        self.assertEqual(code, 2)
        self.assertIn("unit", err)
        self.assertEqual(missing, 2)

    def test_month_only_value(self):
        with temp_dir() as tmp:
            path = write_file(tmp, "in.csv", HEADER + "Gauze,G1,2028-02,4,B2,no,box\n"
                              "Swabs,A1,2026-06,4,B1,no,box\n")
            c = new_db()
            res = importer.import_csv(c, path, TODAY)
        self.assertEqual(res.loaded, 2)
        got = {l.name: l.expiry for l in db.load_lots(c)}
        self.assertEqual(got, {"Gauze": date(2028, 2, 29), "Swabs": date(2026, 6, 30)})


if __name__ == "__main__":
    unittest.main()
