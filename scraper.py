"""
Marktplaats scraper — uses the internal LRP search JSON API.
"""
import asyncio
import logging
import re
from typing import Any

import httpx
from fake_useragent import UserAgent
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

BASE_URL = "https://www.marktplaats.nl/lrp/api/search"

# Maps readable condition labels to Marktplaats attribute values
CONDITION_MAP = {
    "Nieuw": "11",
    "Zo goed als nieuw": "12",
    "Gebruikt": "13",
    "Niet werkend": "14",
}

_ua = UserAgent()


def _headers() -> dict[str, str]:
    return {
        "User-Agent": _ua.random,
        "Accept": "application/json",
        "Accept-Language": "nl-NL,nl;q=0.9",
        "Referer": "https://www.marktplaats.nl/",
    }


def _build_params(search: dict[str, Any], offset: int = 0) -> dict[str, Any]:
    params: dict[str, Any] = {
        "q": search["query"],
        "limit": search.get("results_per_page", 30),
        "offset": offset,
        "sortBy": "DATE",
        "sortOrder": "DECREASING",
    }

    if search.get("category_id"):
        params["l1CategoryId"] = search["category_id"]

    if search.get("max_price"):
        params["priceFrom"] = 1
        params["priceTo"] = search["max_price"]

    if search.get("postcode") and search.get("distance_meters"):
        params["postcode"] = search["postcode"]
        params["distanceMeters"] = search["distance_meters"]

    conditions = search.get("condition", [])
    if conditions:
        attr_values = [CONDITION_MAP[c] for c in conditions if c in CONDITION_MAP]
        if attr_values:
            params["attributesByKey[]"] = [f"condition:{v}" for v in attr_values]

    return params


def _parse_price(raw: Any) -> float | None:
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str):
        cleaned = re.sub(r"[^\d,.]", "", raw).replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return None
    if isinstance(raw, dict):
        amount = raw.get("amount") or raw.get("priceValue")
        if amount is not None:
            return _parse_price(amount)
    return None


def _parse_listing(item: dict, search: dict) -> dict | None:
    item_id = str(item.get("itemId") or item.get("id") or "")
    if not item_id:
        return None

    title = item.get("title", "")
    exclude = search.get("exclude_keywords", [])
    if any(kw.lower() in title.lower() for kw in exclude):
        return None

    price_info = item.get("priceInfo") or item.get("price") or {}
    price = _parse_price(price_info)
    if price is None or price <= 0:
        return None

    seller_info = item.get("sellerInformation") or {}
    location_info = item.get("location") or {}

    attrs = {a.get("key"): a.get("value") for a in item.get("attributes", [])}

    return {
        "id": item_id,
        "search_name": search["name"],
        "title": title,
        "price": price,
        "url": f"https://www.marktplaats.nl/v/a{item_id}.html",
        "seller": seller_info.get("sellerName"),
        "location": location_info.get("cityName") or location_info.get("label"),
        "condition": attrs.get("condition"),
        "date_posted": item.get("date"),
        "image_url": (item.get("pictures") or [{}])[0].get("mediumUrl"),
    }


class MarktplaatsScraper:
    def __init__(self, config: dict):
        self.delay = config["scraper"]["request_delay_seconds"]
        self.timeout = config["scraper"]["timeout_seconds"]
        self.max_retries = config["scraper"]["max_retries"]

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=4, max=30),
        reraise=True,
    )
    async def _fetch_page(
        self, client: httpx.AsyncClient, params: dict
    ) -> dict:
        resp = await client.get(
            BASE_URL,
            params=params,
            headers=_headers(),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    async def fetch_listings(self, search: dict) -> list[dict]:
        results_per_page = search.get("results_per_page", 30)
        listings: list[dict] = []

        async with httpx.AsyncClient(follow_redirects=True) as client:
            params = _build_params(search, offset=0)
            try:
                data = await self._fetch_page(client, params)
            except Exception as exc:
                logger.error("Failed to fetch '%s': %s", search["name"], exc)
                return []

            items = (
                data.get("listings")
                or data.get("ads")
                or data.get("items")
                or []
            )
            logger.debug(
                "Search '%s': got %d raw items", search["name"], len(items)
            )

            for item in items:
                parsed = _parse_listing(item, search)
                if parsed:
                    listings.append(parsed)

            await asyncio.sleep(self.delay)

        return listings
