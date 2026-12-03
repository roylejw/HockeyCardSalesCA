import sqlite3
import unittest

from tracker import db
from tracker.__main__ import fresh_stores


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


if __name__ == "__main__":
    unittest.main()
