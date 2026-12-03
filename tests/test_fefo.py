import random
import unittest
from datetime import date, timedelta

from clinicsupply import db
from clinicsupply.db import Lot
from clinicsupply.fefo import plan_use, sort_fefo
from support import TODAY, add, new_db


def codes(conn, name="Gauze"):
    item_id, _ = db.find_item(conn, name)
    return [l.lot_code for l in sort_fefo(db.load_lots(conn, item_id))]


class FefoTests(unittest.TestCase):
    def test_order_by_expiry(self):
        c = new_db()
        add(c, "Gauze", "2027-05-01", lot="B")
        add(c, "Gauze", "2026-12-01", lot="A")
        add(c, "Gauze", "2028-01-01", lot="C")
        self.assertEqual(codes(c), ["A", "B", "C"])

    def test_no_expiry_last(self):
        c = new_db()
        add(c, "Gauze", "none", lot="A")
        add(c, "Gauze", "2040-01-01", lot="B", received=date(2026, 6, 1))
        self.assertEqual(codes(c), ["B", "A"])

    def test_tie_by_received_date(self):
        c = new_db()
        add(c, "Gauze", "2027-01-01", lot="A", received=date(2026, 5, 1))
        add(c, "Gauze", "2027-01-01", lot="B", received=date(2026, 3, 1))
        self.assertEqual(codes(c), ["B", "A"])

    def test_tie_by_lot_code(self):
        c = new_db()
        add(c, "Gauze", "2027-01-01", lot="Z9")
        add(c, "Gauze", "2027-01-01", lot="A1")
        self.assertEqual(codes(c), ["A1", "Z9"])

    def test_tie_by_lot_id(self):
        # Same expiry, received date, and lot code: the lower id goes first.
        a = Lot(7, 1, "G", "box", "X", date(2027, 1, 1), TODAY, 5, "A", False)
        b = Lot(3, 1, "G", "box", "X", date(2027, 1, 1), TODAY, 5, "B", False)
        self.assertEqual([l.lot_id for l in sort_fefo([a, b])], [3, 7])

    def test_expired_skipped_on_use(self):
        c = new_db()
        add(c, "Gauze", "2026-05-01", qty=5, lot="OLD")
        add(c, "Gauze", "2026-08-01", qty=5, lot="NEW")
        plan = db.use_stock(c, "Gauze", 3, TODAY)
        self.assertEqual([(l.lot_code, n) for l, n in plan.taken], [("NEW", 3)])
        self.assertEqual(plan.expired_skipped, 1)
        old = [l for l in db.load_lots(c) if l.lot_code == "OLD"][0]
        self.assertEqual(old.qty, 5)

    def test_lot_expiring_today_taken_first(self):
        c = new_db()
        add(c, "Gauze", "2026-09-01", qty=5, lot="LATER")
        add(c, "Gauze", TODAY.isoformat(), qty=2, lot="TODAY")
        plan = db.use_stock(c, "Gauze", 4, TODAY)
        self.assertEqual([(l.lot_code, n) for l, n in plan.taken], [("TODAY", 2), ("LATER", 2)])

    def test_shortage_takes_nothing(self):
        c = new_db()
        add(c, "Gauze", "2026-05-01", qty=50, lot="OLD")
        add(c, "Gauze", "2026-08-01", qty=5, lot="NEW")
        plan = db.use_stock(c, "Gauze", 6, TODAY)
        self.assertTrue(plan.short)
        self.assertEqual(plan.usable, 5)
        self.assertEqual(sorted(l.qty for l in db.load_lots(c)), [5, 50])
        self.assertEqual(db.totals(c)[0], 55)  # no move was written

    def test_property_never_skips_an_earlier_usable_lot(self):
        for seed in range(200):
            rng = random.Random(seed)
            lots = []
            for i in range(rng.randint(1, 8)):
                expiry = None if rng.random() < 0.15 else TODAY + timedelta(days=rng.randint(-40, 120))
                lots.append(Lot(i + 1, 1, "G", "box", rng.choice("ABC"), expiry,
                                TODAY - timedelta(days=rng.randint(0, 5)), rng.randint(0, 9),
                                "S", False))
            want = rng.randint(1, 25)
            plan = plan_use(lots, want, TODAY)
            taken = {l.lot_id: n for l, n in plan.taken}
            usable = [l for l in sort_fefo(lots) if l.expiry is None or l.expiry >= TODAY]
            if plan.short:
                self.assertEqual(taken, {}, seed)
                self.assertLess(sum(l.qty for l in usable), want, seed)
                continue
            self.assertEqual(sum(taken.values()), want, seed)
            for i, lot in enumerate(usable):
                if taken.get(lot.lot_id, 0) > 0:
                    for earlier in usable[:i]:  # every earlier usable lot must be emptied
                        self.assertEqual(taken.get(earlier.lot_id, 0), earlier.qty, seed)
            expired_ids = {l.lot_id for l in lots if l.expiry and l.expiry < TODAY}
            self.assertFalse(expired_ids & set(taken), seed)


if __name__ == "__main__":
    unittest.main()
