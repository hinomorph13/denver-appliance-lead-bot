"""Facebook group scraper; requires user-supplied session cookies."""

import asyncio
import logging
import random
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
MOBILE_USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1"
)


class FacebookScraper(BaseScraper):
    def __init__(self, settings) -> None:
        self.settings = settings

    async def fetch_recent(self) -> list[RawPost]:
        cookies = self.settings.FB_COOKIES.strip()
        group_urls = [
            line.strip()
            for line in self.settings.FB_GROUP_URLS.splitlines()
            if line.strip()
        ]
        if not cookies or not group_urls:
            LOGGER.info(
                "Facebook scraper skipped (no FB_COOKIES or FB_GROUP_URLS configured)"
            )
            return []

        headers = {
            "Cookie": cookies,
            "User-Agent": MOBILE_USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        }
        async with httpx.AsyncClient(
            headers=headers, timeout=20, follow_redirects=True
        ) as client:
            posts: list[RawPost] = []
            for index, group_url in enumerate(group_urls):
                if index:
                    await asyncio.sleep(random.uniform(3, 7))
                try:
                    response = await client.get(group_url)
                    response.raise_for_status()
                except httpx.HTTPError:
                    LOGGER.exception("Facebook group fetch failed for %s", group_url)
                    continue
                posts.extend(self._parse_posts(response.text, group_url))
            LOGGER.info("Found %d candidates in Facebook groups", len(posts))
            return posts

    @staticmethod
    def _parse_posts(html: str, base_url: str) -> list[RawPost]:
        soup = BeautifulSoup(html, "html.parser")
        posts: list[RawPost] = []
        for message in soup.select("div[data-ft], article, .story_body_container"):
            text = message.get_text(" ", strip=True)
            if not text:
                continue
            combined = f"{text[:300]}\n{text}"
            if not (
                has_brand_mention(combined)
                and has_candidate_keywords(combined)
                and contains_geo(combined)
            ):
                continue
            link = message.select_one("a[href*='/groups/'], a[href*='/permalink/']")
            href = link.get("href") if link else None
            url = urljoin(base_url, href) if isinstance(href, str) else base_url
            parsed = urlparse(url)
            external_id = parsed.path.rstrip("/").split("/")[-1] or parsed.path
            posts.append(
                RawPost(
                    source="Facebook Group",
                    external_id=external_id,
                    title=text.split("\n")[0][:200],
                    text=text[:10000],
                    category=base_url,
                    url=url,
                )
            )
        return posts
