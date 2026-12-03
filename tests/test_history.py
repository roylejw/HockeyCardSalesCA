import sqlite3
import unittest

from tracker import db
from tracker.__main__ import fresh_stores, price_history


def memory_db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(db.SCHEMA)
    return conn


class StaleStoreTest(unittest.TestCase):
    def test_store_hidden_after_three_days_of_failures(self):
        conn = memory_db()
        rows = [("2026-12-03T12:00:00+00:00", "Good", 1), ("2026-12-01T12:00:00+00:00", "Blip", 1),
                ("2026-12-03T12:00:00+00:00", "Blip", 0), ("2026-11-29T12:00:00+00:00", "Blocked", 1),
                ("2026-12-03T12:00:00+00:00", "Blocked", 0)]
        conn.executemany("INSERT INTO runs VALUES (?, ?, ?, 1, NULL)", rows)
        self.assertEqual(set(fresh_stores(conn)), {"Good", "Blip"})

    def test_empty_database(self):
        self.assertEqual(fresh_stores(memory_db()), {})


class PriceHistoryTest(unittest.TestCase):
    def prices(self, conn):
        return [tuple(r) for r in conn.execute("SELECT ts, price, regular, in_stock FROM prices ORDER BY ts")]

    def test_only_changes_are_stored(self):
        conn = memory_db()
        seen = [("d1", 100, None, True), ("d2", 100, None, True), ("d3", 80, 100, True), ("d4", 80, 100, False),
                ("d5", 80, 100, False), ("d6", 100, None, True)]
        for ts, price, regular, stock in seen:
            db.record_price(conn, 1, {"price": price, "regular": regular, "in_stock": stock}, ts)
        self.assertEqual([r[0] for r in self.prices(conn)], ["d1", "d3", "d4", "d6"])

    def test_compact_matches_recording_changes(self):
        conn = memory_db()
        rows = [("d1", 100, None, 1), ("d2", 100, None, 1), ("d3", 80, 100, 1), ("d4", 80, 100, 0), ("d5", 80, 100, 0),
                ("d6", 100, None, 1)]
        conn.executemany("INSERT INTO prices VALUES (1, ?, ?, ?, ?)", rows)
        conn.commit()
        db.compact(conn)
        self.assertEqual([r[0] for r in self.prices(conn)], ["d1", "d3", "d4", "d6"])

    def test_price_older_than_the_window_still_counts(self):
        conn = memory_db()
        conn.executemany("INSERT INTO prices VALUES (1, ?, ?, NULL, 1)", [("2026-01-01", 120), ("2026-02-01", 100)])
        self.assertEqual([(h["ts"], h["price"]) for h in price_history(conn, 1, "2026-06-01")], [("2026-06-01", 100)])


if __name__ == "__main__":
    unittest.main()
