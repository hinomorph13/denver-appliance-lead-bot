"""Houzz public discussions scraper for Sub-Zero / Wolf repair leads."""

import asyncio
import logging
import re
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from src.models import RawPost
from src.scrapers.base import (
    BaseScraper,
    contains_geo,
    has_brand_mention,
    has_candidate_keywords,
)

LOGGER = logging.getLogger(__name__)
BOARDS = (
    "https://www.houzz.com/discussions/appliances",
    "https://www.houzz.com/discussions/kitchens",
)
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class HouzzScraper(BaseScraper):
    async def fetch_recent(self) -> list[RawPost]:
        headers = {"User-Agent": USER_AGENT}
        async with httpx.AsyncClient(
            headers=headers, timeout=20, follow_redirects=True
        ) as client:
            posts: list[RawPost] = []
            seen: set[str] = set()
            for index, board_url in enumerate(BOARDS):
                if index:
                    await asyncio.sleep(3)
                try:
                    response = await client.get(board_url)
                    response.raise_for_status()
                except httpx.HTTPError:
                    LOGGER.exception("Houzz board fetch failed for %s", board_url)
                    continue
                for topic in self._parse_topics(response.text, board_url):
                    if topic.external_id in seen:
                        continue
                    seen.add(topic.external_id)
                    combined = f"{topic.title}\n{topic.text}"
                    if has_brand_mention(combined) and contains_geo(combined):
                        posts.append(topic)
            LOGGER.info("Found %d candidates on Houzz", len(posts))
            return posts

    @staticmethod
    def _parse_topics(html: str, board_url: str) -> list[RawPost]:
        soup = BeautifulSoup(html, "html.parser")
        topics: list[RawPost] = []
        for row in soup.select(
            "a[href*='/discussions/'], h3 a[href], h2 a[href], .s-title-link"
        ):
            href = row.get("href")
            if not isinstance(href, str) or "/discussions/" not in href:
                continue
            url = urljoin(board_url, href)
            parsed = urlparse(url)
            if parsed.hostname and "houzz.com" not in parsed.hostname:
                continue
            path = parsed.path.rstrip("/").split("/")
            external_id = path[-1] if path[-1] else path[-2]
            title = row.get_text(" ", strip=True)
            if not title or not external_id:
                continue
            topics.append(
                RawPost(
                    source="houzz",
                    external_id=external_id,
                    title=title[:500],
                    category="discussions",
                    url=url,
                )
            )
        return topics
