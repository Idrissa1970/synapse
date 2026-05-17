"""
Price analysis — computes market average and flags bargains.
"""
import logging
from dataclasses import dataclass

from database import Database

logger = logging.getLogger(__name__)


@dataclass
class BargainResult:
    listing: dict
    market_avg: float
    discount_pct: float
    is_bargain: bool
    reason: str


async def analyze(
    listings: list[dict],
    search: dict,
    db: Database,
) -> list[BargainResult]:
    """
    For every listing:
      1. Record its price into the price history.
      2. Compute the running market average.
      3. Flag the listing as a bargain when price is sufficiently below avg.
    """
    threshold = search.get("bargain_threshold", 0.30)
    min_samples = search.get("min_listings_for_avg", 5)
    search_name = search["name"]

    # Record all prices first so the average is as fresh as possible
    for listing in listings:
        await db.record_price(search_name, listing["price"])

    sample_count = await db.count_price_samples(search_name)
    market_avg = await db.get_market_average(search_name)

    results: list[BargainResult] = []

    for listing in listings:
        if market_avg is None or sample_count < min_samples:
            results.append(
                BargainResult(
                    listing=listing,
                    market_avg=0.0,
                    discount_pct=0.0,
                    is_bargain=False,
                    reason=f"Not enough price samples yet ({sample_count}/{min_samples})",
                )
            )
            continue

        discount = (market_avg - listing["price"]) / market_avg
        is_bargain = discount >= threshold

        reason = (
            f"{discount:.0%} below market avg (€{market_avg:.0f})"
            if is_bargain
            else f"Only {discount:.0%} below avg"
        )

        results.append(
            BargainResult(
                listing=listing,
                market_avg=market_avg,
                discount_pct=discount,
                is_bargain=is_bargain,
                reason=reason,
            )
        )
        if is_bargain:
            logger.info(
                "BARGAIN [%s] %s — €%.0f (avg €%.0f, -%d%%)",
                search_name,
                listing["title"],
                listing["price"],
                market_avg,
                discount * 100,
            )

    return results
