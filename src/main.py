import os, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

def _start_health_server():
    port = int(os.environ.get("PORT", 8080))
    class H(BaseHTTPRequestHandler):
        def _reply(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(b"OK")
        def do_GET(self):
            if self.path.split("?", 1)[0] in ("/", "/ping"):
                self._reply()
            else:
                self.send_error(404)
        def do_HEAD(self):
            if self.path.split("?", 1)[0] in ("/", "/ping"):
                self._reply()
            else:
                self.send_error(404)
        def log_message(self, *a): pass
    HTTPServer(("0.0.0.0", port), H).serve_forever()

threading.Thread(target=_start_health_server, daemon=True).start()

"""Application entry point and polling loop."""

import asyncio
import logging
from typing import Any

from src.config import Settings
from src.database import LeadDatabase
from src.llm_filter import LLMFilter
from src.scrapers.craigslist_scraper import CraigslistScraper
from src.scrapers.facebook_scraper import FacebookScraper
from src.scrapers.houzz_scraper import HouzzScraper
from src.scrapers.nextdoor_scraper import NextdoorScraper
from src.scrapers.reddit_scraper import RedditScraper
from src.telegram_notifier import TelegramNotifier
from src.scrapers.web_forum_scraper import WebForumScraper


LOGGER = logging.getLogger(__name__)


async def run() -> None:
    settings = Settings()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    database = LeadDatabase(settings.DB_PATH)
    await database.open()
    llm_filter = LLMFilter(settings)
    notifier = TelegramNotifier(settings)
    core_scrapers: list[tuple[str, Any]] = [
        ("Reddit", RedditScraper(settings)),
        ("Craigslist", CraigslistScraper()),
    ]
    optional_scrapers: list[tuple[str, Any]] = []
    if settings.ENABLE_HOUZZ:
        optional_scrapers.append(("Houzz", HouzzScraper()))
    if settings.ENABLE_WEB_SEARCH:
        optional_scrapers.append(("WebForum", WebForumScraper()))
    optional_scrapers.append(("Facebook", FacebookScraper(settings)))
    optional_scrapers.append(("Nextdoor", NextdoorScraper(settings)))
    scrapers: list[tuple[str, Any]] = []
    for name, scraper in core_scrapers + optional_scrapers:
        try:
            scrapers.append((name, scraper))
        except Exception:
            LOGGER.exception("Failed to initialize %s scraper", name)
    try:
        while True:
            LOGGER.info("Starting source scan")
            for name, scraper in scrapers:
                try:
                    posts = await scraper.fetch_recent()
                except Exception:
                    LOGGER.exception("Source scraper %s failed", name)
                    continue

                for post in posts:
                    if await database.is_processed(post.source, post.external_id):
                        continue
                    try:
                        lead = await llm_filter.classify(post)
                    except Exception:
                        LOGGER.exception(
                            "LLM classification failed for %s", post.url
                        )
                        continue

                    if lead.is_valid_lead:
                        try:
                            await notifier.send_lead(post, lead)
                        except Exception:
                            LOGGER.exception(
                                "Telegram notification failed for %s", post.url
                            )
                            continue
                        LOGGER.info("Sent lead notification for %s", post.url)
                    await database.mark_processed(
                        post.source,
                        post.external_id,
                        post.url,
                        lead.is_valid_lead,
                    )
            LOGGER.info(
                "Scan complete; next scan in %d minutes",
                settings.CHECK_INTERVAL_MINUTES,
            )
            await asyncio.sleep(settings.CHECK_INTERVAL_MINUTES * 60)
    finally:
        await notifier.close()
        await llm_filter.close()
        await database.close()


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        LOGGER.info("Shutdown requested")


if __name__ == "__main__":
    main()
