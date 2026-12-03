import unittest
from datetime import date, timedelta

from clinicsupply import db, reports
from clinicsupply.dates import check_far, days_left, days_text, parse_date, parse_expiry, state
from clinicsupply.errors import CseError
from support import TODAY, add, new_db


class DateTests(unittest.TestCase):
    def test_month_only_means_last_day(self):
        self.assertEqual(parse_expiry("2026-06"), date(2026, 6, 30))
        self.assertEqual(parse_expiry("2027-12"), date(2027, 12, 31))
        self.assertIsNone(parse_expiry("none"))

    def test_leap_year(self):
        self.assertEqual(parse_expiry("2028-02"), date(2028, 2, 29))
        self.assertEqual(parse_expiry("2027-02"), date(2027, 2, 28))
        self.assertEqual(parse_date("2028-02-29"), date(2028, 2, 29))
        with self.assertRaises(CseError) as cm:
            parse_date("2027-02-29")
        self.assertEqual(cm.exception.code, "CSE004")

    def test_invalid_date(self):
        for bad in ["2027-02-30", "2027-13-01", "2027-00", "2027-04-31", "soon", "", "27-01-01"]:
            with self.subTest(bad=bad), self.assertRaises(CseError) as cm:
                parse_expiry(bad)
            self.assertEqual(cm.exception.code, "CSE004")

    def test_far_date(self):
        limit = date(2041, 6, 1)
        check_far(limit, TODAY)  # exactly 15 years is allowed
        with self.assertRaises(CseError) as cm:
            check_far(limit + timedelta(days=1), TODAY)
        self.assertEqual(cm.exception.code, "CSE006")
        check_far(limit + timedelta(days=1), TODAY, confirm=True)
        conn = new_db()
        with self.assertRaises(CseError):
            add(conn, "Gauze", "2099-01-01")
        self.assertEqual(db.load_lots(conn, include_empty=True), [])  # nothing was saved

    def test_days_left(self):
        self.assertEqual(days_left(date(2026, 6, 30), TODAY), 29)
        self.assertEqual(days_left(date(2026, 5, 20), TODAY), -12)
        self.assertEqual(days_text(date(2026, 5, 20), TODAY), "expired 12 days ago")
        self.assertEqual(days_text(TODAY, TODAY), "expires today")
        self.assertEqual(days_text(date(2026, 6, 24), TODAY), "23 days left")
        self.assertEqual(days_text(date(2026, 6, 2), TODAY), "1 day left")

    def test_window_edges(self):
        want = {29: "SOON30", 30: "SOON30", 31: "SOON60", 60: "SOON60",
                61: "SOON90", 90: "SOON90", 91: "OK"}
        conn = new_db()
        for n, label in want.items():
            with self.subTest(days=n):
                self.assertEqual(state(TODAY + timedelta(days=n), TODAY), label)
            add(conn, f"Item {n}", (TODAY + timedelta(days=n)).isoformat(), lot=f"L{n}")
        lines, _ = reports.expiring_lines(db.load_lots(conn), TODAY)
        placed = {int(l.split("Item ")[1].split()[0]): l.split()[0] for l in lines}
        self.assertEqual(placed, {n: g for n, g in want.items() if g != "OK"})


if __name__ == "__main__":
    unittest.main()
