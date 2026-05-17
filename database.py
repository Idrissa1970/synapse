import aiosqlite
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

CREATE_LISTINGS = """
CREATE TABLE IF NOT EXISTS listings (
    id          TEXT PRIMARY KEY,
    search_name TEXT NOT NULL,
    title       TEXT NOT NULL,
    price       REAL NOT NULL,
    url         TEXT NOT NULL,
    seller      TEXT,
    location    TEXT,
    condition   TEXT,
    date_posted TEXT,
    seen_at     TEXT NOT NULL,
    alerted     INTEGER DEFAULT 0
)
"""

CREATE_PRICE_HISTORY = """
CREATE TABLE IF NOT EXISTS price_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    search_name TEXT NOT NULL,
    price       REAL NOT NULL,
    recorded_at TEXT NOT NULL
)
"""


class Database:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = path

    async def init(self):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(CREATE_LISTINGS)
            await db.execute(CREATE_PRICE_HISTORY)
            await db.commit()
        logger.info("Database initialised at %s", self.path)

    async def is_known(self, listing_id: str) -> bool:
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT 1 FROM listings WHERE id = ?", (listing_id,)
            ) as cur:
                return await cur.fetchone() is not None

    async def save_listing(self, listing: dict):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT OR IGNORE INTO listings
                  (id, search_name, title, price, url, seller, location,
                   condition, date_posted, seen_at, alerted)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    listing["id"],
                    listing["search_name"],
                    listing["title"],
                    listing["price"],
                    listing["url"],
                    listing.get("seller"),
                    listing.get("location"),
                    listing.get("condition"),
                    listing.get("date_posted"),
                    datetime.utcnow().isoformat(),
                    0,
                ),
            )
            await db.commit()

    async def mark_alerted(self, listing_id: str):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE listings SET alerted = 1 WHERE id = ?", (listing_id,)
            )
            await db.commit()

    async def record_price(self, search_name: str, price: float):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO price_history (search_name, price, recorded_at) VALUES (?,?,?)",
                (search_name, price, datetime.utcnow().isoformat()),
            )
            await db.commit()

    async def get_market_average(self, search_name: str, limit: int = 50) -> float | None:
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                """
                SELECT AVG(price) FROM (
                    SELECT price FROM price_history
                    WHERE search_name = ?
                    ORDER BY recorded_at DESC
                    LIMIT ?
                )
                """,
                (search_name, limit),
            ) as cur:
                row = await cur.fetchone()
                return row[0] if row and row[0] is not None else None

    async def count_price_samples(self, search_name: str) -> int:
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT COUNT(*) FROM price_history WHERE search_name = ?",
                (search_name,),
            ) as cur:
                row = await cur.fetchone()
                return row[0] if row else 0
