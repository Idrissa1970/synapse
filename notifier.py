"""
Telegram notifier — sends bargain alerts.
"""
import logging

from telegram import Bot
from telegram.constants import ParseMode

logger = logging.getLogger(__name__)

ALERT_TEMPLATE = """
🔥 *Bonne affaire détectée !*

🔍 *Recherche :* {search_name}
📦 *Titre :* {title}
💰 *Prix :* €{price:.0f}
📊 *Moyenne marché :* €{market_avg:.0f}
📉 *Réduction :* `-{discount_pct:.0%}`
📍 *Lieu :* {location}
🏷️ *État :* {condition}
🔗 [Voir l\'annonce]({url})
""".strip()


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str):
        self.bot = Bot(token=token)
        self.chat_id = chat_id

    async def send_bargain(self, result) -> bool:
        listing = result.listing
        text = ALERT_TEMPLATE.format(
            search_name=listing["search_name"],
            title=listing["title"],
            price=listing["price"],
            market_avg=result.market_avg,
            discount_pct=result.discount_pct,
            location=listing.get("location") or "N/A",
            condition=listing.get("condition") or "N/A",
            url=listing["url"],
        )
        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=text,
                parse_mode=ParseMode.MARKDOWN,
                disable_web_page_preview=False,
            )
            logger.info("Alert sent for listing %s", listing["id"])
            return True
        except Exception as exc:
            logger.error("Telegram send failed: %s", exc)
            return False

    async def send_startup(self, searches: list[dict]):
        names = ", ".join(s["name"] for s in searches)
        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=f"✅ *Marktplaats Bargain Bot démarré*\n\nRecherches actives : {names}",
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception as exc:
            logger.warning("Could not send startup message: %s", exc)
