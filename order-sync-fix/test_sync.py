"""Shows the original script failing, then checks the fixed one.

    python -m unittest -v
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path

import after
import before
from mock_api import BAD_ORDER_ID, REPEATED_ORDER_ID, TOKEN, TOTAL_ORDERS, MockApi

GOOD_ORDERS = TOTAL_ORDERS - 1  # one order has an unusable amount


class SyncCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = str(Path(folder.name) / "orders.db")
        self.waits = []

    def query(self, sql, *args):
        db = sqlite3.connect(self.db)
        try:
            return db.execute(sql, args).fetchall()
        finally:
            db.close()

    def run_after(self, api, token=TOKEN):
        return after.sync(api.url, self.db, token, sleep=self.waits.append)


class BeforeTest(SyncCase):
    def test_one_bad_order_stops_it_and_reruns_create_duplicates(self):
        with MockApi() as api:
            with self.assertRaises(ValueError):
                before.sync(api.url, self.db)
            api.request_count = 0
            with self.assertRaises(ValueError):
                before.sync(api.url, self.db)
        rows, distinct = self.query("SELECT COUNT(*), COUNT(DISTINCT id) FROM orders")[0]
        self.assertEqual((rows, distinct), (32, 16))

    def test_it_only_ever_reads_the_first_page(self):
        with MockApi(faults={}) as api:
            api.orders[16]["amount"] = "27.19"  # even with the bad order repaired
            before.sync(api.url, self.db)
        self.assertEqual(self.query("SELECT COUNT(*) FROM orders")[0][0], 20)


class AfterTest(SyncCase):
    def test_saves_every_good_order_despite_a_500_and_a_429(self):
        with MockApi() as api:
            result = self.run_after(api)
        self.assertEqual(result, {"saved": GOOD_ORDERS, "rejected": 1})
        self.assertEqual(self.query("SELECT COUNT(*) FROM orders")[0][0], GOOD_ORDERS)
        self.assertEqual(self.waits, [1, 0])  # backoff after 500, Retry-After on 429

    def test_running_twice_adds_nothing_and_picks_up_changes(self):
        with MockApi(faults={}) as api:
            self.run_after(api)
            api.orders[0]["status"] = "refunded"
            self.run_after(api)
        self.assertEqual(self.query("SELECT COUNT(*) FROM orders")[0][0], GOOD_ORDERS)
        self.assertEqual(self.query("SELECT status FROM orders WHERE id = 'ORD-0001'"),
                         [("refunded",)])

    def test_repeated_order_is_stored_once(self):
        with MockApi(faults={}) as api:
            self.run_after(api)
        self.assertEqual(self.query("SELECT COUNT(*) FROM orders WHERE id = ?",
                                    REPEATED_ORDER_ID), [(1,)])

    def test_bad_order_is_reported_with_a_reason(self):
        with MockApi(faults={}) as api:
            self.run_after(api)
        report = Path(self.db).with_name("rejected.csv").read_text(encoding="utf-8")
        self.assertIn(BAD_ORDER_ID, report)
        self.assertIn("N/A", report)

    def test_money_is_stored_exactly(self):
        with MockApi(faults={}) as api:
            self.run_after(api)
        self.assertEqual(self.query("SELECT amount_cents FROM orders WHERE id = 'ORD-0001'"),
                         [(1107,)])

    def test_failure_halfway_changes_nothing(self):
        with MockApi(faults={}) as api:
            self.run_after(api)
            api.orders[0]["status"] = "refunded"
            api.request_count = 0
            api.faults = {n: 500 for n in range(2, 20)}  # page 2 never recovers
            with self.assertRaises(after.SyncError):
                self.run_after(api)
        self.assertEqual(self.query("SELECT status FROM orders WHERE id = 'ORD-0001'"),
                         [("paid",)])

    def test_wrong_token_fails_at_once(self):
        with MockApi(faults={}) as api:
            with self.assertRaises(after.SyncError):
                self.run_after(api, token="wrong")
            self.assertEqual(api.request_count, 1)

    def test_rejects_prices_that_make_no_sense(self):
        for amount in ("-5.00", "1.999", "NaN", "Infinity", ""):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                after.clean({"id": "X", "email": "a@example.com",
                             "amount": amount, "status": "paid"})


if __name__ == "__main__":
    unittest.main()
