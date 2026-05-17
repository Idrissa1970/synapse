"""
Marktplaats Bargain Bot — entry point.

Usage:
    python main.py                  # run continuously (scheduler)
    python main.py --once           # single scan then exit
    python main.py --test-notifier  # send a test Telegram message
"""
import argparse
import asyncio
import logging
import sys
from pathlib import Path

import yaml
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from rich.logging import RichHandler

from analyzer import analyze
from database import Database
from notifier import TelegramNotifier
from scraper import MarktplaatsScraper

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger(__name__)


def load_config(path: str = "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


async def run_scan(
    scraper: MarktplaatsScraper,
    db: Database,
    notifier: TelegramNotifier,
    searches: list[dict],
):
    for search in searches:
        logger.info("Scanning: %s", search["name"])
        listings = await scraper.fetch_listings(search)

        if not listings:
            logger.warning("No listings found for '%s'", search["name"])
            continue

        logger.info("  %d listings fetched", len(listings))
        results = await analyze(listings, search, db)

        for result in results:
            if not result.is_bargain:
                continue

            listing = result.listing
            already_known = await db.is_known(listing["id"])
            if already_known:
                logger.debug("Already seen: %s", listing["id"])
                continue

            await db.save_listing(listing)
            sent = await notifier.send_bargain(result)
            if sent:
                await db.mark_alerted(listing["id"])

        # Save non-bargain listings too (for price history tracking)
        for result in results:
            if not result.is_bargain:
                listing = result.listing
                if not await db.is_known(listing["id"]):
                    await db.save_listing(listing)


async def test_notifier(config: dict):
    notifier = TelegramNotifier(
        token=config["telegram"]["token"],
        chat_id=config["telegram"]["chat_id"],
    )
    try:
        await notifier.bot.send_message(
            chat_id=config["telegram"]["chat_id"],
            text="✅ Test message from Marktplaats Bargain Bot — connection OK!",
        )
        print("Test message sent successfully.")
    except Exception as exc:
        print(f"Failed: {exc}")
        sys.exit(1)


async def main_async(args: argparse.Namespace):
    config = load_config()

    if args.test_notifier:
        await test_notifier(config)
        return

    db = Database(config["database"]["path"])
    await db.init()

    scraper = MarktplaatsScraper(config)
    notifier = TelegramNotifier(
        token=config["telegram"]["token"],
        chat_id=config["telegram"]["chat_id"],
    )
    searches = config["searches"]

    await notifier.send_startup(searches)

    if args.once:
        await run_scan(scraper, db, notifier, searches)
        return

    interval = config["scheduler"]["interval_minutes"]
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        run_scan,
        "interval",
        minutes=interval,
        args=[scraper, db, notifier, searches],
        id="scan",
        next_run_time=__import__("datetime").datetime.now(),  # run immediately
    )
    scheduler.start()
    logger.info("Scheduler started — scanning every %d minutes", interval)

    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped.")
        scheduler.shutdown()


def main():
    parser = argparse.ArgumentParser(description="Marktplaats Bargain Bot")
    parser.add_argument(
        "--once", action="store_true", help="Run a single scan and exit"
    )
    parser.add_argument(
        "--test-notifier",
        action="store_true",
        help="Send a test Telegram message and exit",
    )
    parser.add_argument(
        "--config", default="config.yaml", help="Path to config file"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
