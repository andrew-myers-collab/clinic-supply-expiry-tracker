import unittest

from clinicsupply import db
from clinicsupply.errors import CseError
from support import TODAY, add, new_db


def move_count(c):
    return c.execute("SELECT COUNT(*) FROM moves").fetchone()[0]


class MoveTests(unittest.TestCase):
    def test_receive_merges_same_item_lot_and_expiry(self):
        c = new_db()
        a = add(c, "Gauze", "2027-02-28", qty=40, lot="G123")
        b = add(c, "gauze", "2027-02-28", qty=5, lot="G123")  # same item, name case ignored
        d = add(c, "Gauze", "2027-03-31", qty=5, lot="G123")  # different expiry: new lot
        self.assertTrue(b.merged and not a.merged and not d.merged)
        self.assertEqual(a.lot_id, b.lot_id)
        lots = {l.lot_id: l for l in db.load_lots(c)}
        self.assertEqual(lots[a.lot_id].qty, 45)
        self.assertEqual(lots[a.lot_id].expiry.isoformat(), "2027-02-28")  # expiry never changes
        self.assertEqual(len(lots), 2)

    def test_discard_reason_rules(self):
        c = new_db()
        old = add(c, "Saline", "2026-05-20", qty=25, lot="S77").lot_id
        fresh = add(c, "Saline", "2027-05-20", qty=10, lot="S78").lot_id
        with self.assertRaises(CseError) as cm:
            db.discard_lot(c, fresh, "", TODAY)
        self.assertEqual(cm.exception.code, "CSE003")
        self.assertEqual(db.get_lot(c, fresh).qty, 10)
        _, reason = db.discard_lot(c, old, "", TODAY)
        self.assertEqual(reason, "expired")
        self.assertEqual(db.get_lot(c, old).qty, 0)
        db.discard_lot(c, fresh, "box was crushed", TODAY)
        row = c.execute("SELECT delta, kind, reason FROM moves WHERE lot_id = ? "
                        "AND kind = 'discard'", (fresh,)).fetchone()
        self.assertEqual(row, (-10, "discard", "box was crushed"))
        with self.assertRaises(CseError) as cm:  # nothing left to discard
            db.discard_lot(c, fresh, "again", TODAY)
        self.assertEqual(cm.exception.code, "CSE008")

    def test_adjust(self):
        c = new_db()
        lot = add(c, "Gauze", "2027-02-28", qty=10, lot="G1").lot_id
        db.adjust_lot(c, lot, -3, "count was wrong", TODAY)
        db.adjust_lot(c, lot, 2, "found a box", TODAY)
        self.assertEqual(db.get_lot(c, lot).qty, 9)
        with self.assertRaises(CseError) as cm:
            db.adjust_lot(c, lot, -10, "too many", TODAY)
        self.assertEqual(cm.exception.code, "CSE013")
        with self.assertRaises(CseError) as cm:
            db.adjust_lot(c, lot, 1, "", TODAY)
        self.assertEqual(cm.exception.code, "CSE003")
        self.assertEqual(db.get_lot(c, lot).qty, 9)

    def test_qty_equals_sum_of_moves(self):
        c = new_db()
        a = add(c, "Gauze", "2027-02-28", qty=40, lot="G1").lot_id
        add(c, "Gauze", "2028-02-28", qty=30, lot="G2")
        add(c, "Saline", "2026-05-01", qty=9, lot="S1")
        db.use_stock(c, "Gauze", 55, TODAY)
        db.adjust_lot(c, a, 4, "recount", TODAY)
        db.discard_lot(c, a, "damaged", TODAY)
        moves, lots, bad = db.totals(c)
        self.assertEqual(moves, lots)
        self.assertEqual(bad, 0)
        self.assertEqual(lots, 24)  # Gauze G2 has 15 left, G1 is empty, Saline has 9

    def test_transaction_rolls_back(self):
        c = new_db()
        a = add(c, "Gauze", "2027-02-28", qty=10, lot="G1").lot_id
        before = (move_count(c), db.get_lot(c, a).qty)
        with self.assertRaises(CseError):
            # The second move fails, so the first move must not stay.
            db.apply_moves(c, [(a, -4, "use", ""), (a, -50, "use", "")], TODAY)
        self.assertEqual((move_count(c), db.get_lot(c, a).qty), before)
        with self.assertRaises(CseError):
            db.add_lot(c, "Saline", "2027-01-01", 0, TODAY)  # bad qty: no item is created
        self.assertEqual(c.execute("SELECT COUNT(*) FROM items").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
