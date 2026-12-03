import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "prices.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY,
    store TEXT NOT NULL,
    sport TEXT NOT NULL DEFAULT 'hockey',
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    product_key TEXT NOT NULL,
    image TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL
);
-- One row per change: a price holds until the listing's next row.
CREATE TABLE IF NOT EXISTS prices (
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    ts TEXT NOT NULL,
    price REAL NOT NULL,
    regular REAL,
    in_stock INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS prices_listing_ts ON prices(listing_id, ts);
CREATE TABLE IF NOT EXISTS runs (
    ts TEXT NOT NULL,
    store TEXT NOT NULL,
    ok INTEGER NOT NULL,
    listings INTEGER NOT NULL,
    error TEXT
);
"""


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(listings)")}
    if "sport" not in cols:  # databases created before baseball was added
        conn.execute("ALTER TABLE listings ADD COLUMN sport TEXT NOT NULL DEFAULT 'hockey'")
    if conn.execute("PRAGMA user_version").fetchone()[0] < 1:
        compact(conn)  # databases created when every run stored every price
    return conn


def compact(conn):
    """Drop price rows that repeat the listing's previous row, then shrink the file."""
    conn.execute("""
        DELETE FROM prices WHERE rowid IN (
            SELECT rowid FROM (
                SELECT rowid, price, regular, in_stock, LAG(ts) OVER w AS prev_ts, LAG(price) OVER w AS prev_price,
                       LAG(regular) OVER w AS prev_regular, LAG(in_stock) OVER w AS prev_stock
                FROM prices WINDOW w AS (PARTITION BY listing_id ORDER BY ts, rowid))
            WHERE prev_ts IS NOT NULL AND price = prev_price AND regular IS prev_regular AND in_stock = prev_stock)""")
    conn.execute("PRAGMA user_version = 1")
    conn.commit()
    conn.execute("VACUUM")


def upsert_listing(conn, store, item, info, ts):
    conn.execute(
        """INSERT INTO listings (store, sport, url, title, product_key, image, first_seen, last_seen)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(url) DO UPDATE SET sport=excluded.sport, title=excluded.title,
               product_key=excluded.product_key, image=COALESCE(excluded.image, listings.image),
               last_seen=excluded.last_seen""",
        (store, info["sport"], item["url"], item["title"], info["key"], item.get("image"), ts, ts),
    )
    return conn.execute("SELECT id FROM listings WHERE url = ?", (item["url"],)).fetchone()["id"]


def record_price(conn, listing_id, item, ts):
    """Store the price only if it, the regular price or the stock status changed since the last row."""
    last = conn.execute("SELECT price, regular, in_stock FROM prices WHERE listing_id = ? ORDER BY ts DESC LIMIT 1",
                        (listing_id,)).fetchone()
    if last and tuple(last) == (item["price"], item["regular"], int(item["in_stock"])):
        return
    conn.execute(
        "INSERT INTO prices (listing_id, ts, price, regular, in_stock) VALUES (?, ?, ?, ?, ?)",
        (listing_id, ts, item["price"], item["regular"], int(item["in_stock"])),
    )
