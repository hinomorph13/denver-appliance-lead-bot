"""Nextdoor neighborhood feed scraper; requires user-supplied session cookies."""

import logging
from urllib.parse import urlencode

import httpx
from bs4 import BeautifulSoup

from src.models import RawPost
from src.scrapers.base import BaseScraper, contains_geo, has_candidate_keywords


LOGGER = logging.getLogger(__name__)
SEARCH_TERMS = ("Sub-Zero", "Subzero", "Wolf")
FEED_URL = "https://nextdoor.com/api/v1/feedRemoteSearch"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class NextdoorScraper(BaseScraper):
    def __init__(self, settings) -> None:
        self.settings = settings

    async def fetch_recent(self) -> list[RawPost]:
        cookies = self.settings.NEXTDOOR_COOKIES.strip()
        if not cookies:
            LOGGER.info("Nextdoor scraper skipped (no NEXTDOOR_COOKIES configured)")
            return []

        headers = {
            "Cookie": cookies,
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        async with httpx.AsyncClient(
            headers=headers, timeout=20, follow_redirects=True
        ) as client:
            posts: list[RawPost] = []
            seen: set[str] = set()
            for term in SEARCH_TERMS:
                query = urlencode({"query": term, "posts": "1"})
                try:
                    response = await client.get(f"{FEED_URL}?{query}")
                    response.raise_for_status()
                except httpx.HTTPError:
                    LOGGER.exception("Nextdoor search failed for %r", term)
                    continue
                for post in self._parse_feed(response.text, term):
                    if post.external_id in seen:
                        continue
                    seen.add(post.external_id)
                    posts.append(post)
            LOGGER.info("Found %d candidates on Nextdoor", len(posts))
            return posts

    @staticmethod
    def _parse_feed(html: str, term: str) -> list[RawPost]:
        soup = BeautifulSoup(html, "html.parser")
        posts: list[RawPost] = []
        for card in soup.select("div[data-post-id], article, .post-card"):
            text = card.get_text(" ", strip=True)
            if not text:
                continue
            external_id = card.get("data-post-id")
            if not isinstance(external_id, str) or not external_id:
                continue
            link = card.select_one("a[href*='/posts/'], a[href*='/feed/']")
            href = link.get("href") if link else None
            url = f"https://nextdoor.com{href}" if isinstance(href, str) else "https://nextdoor.com"
            combined = f"{text[:300]}\n{text}"
            if not has_candidate_keywords(combined) or not contains_geo(combined):
                continue
            posts.append(
                RawPost(
                    source="Nextdoor Denver",
                    external_id=external_id,
                    title=text.split("\n")[0][:200],
                    text=text[:10000],
                    category=term,
                    url=url,
                )
            )
        return posts
