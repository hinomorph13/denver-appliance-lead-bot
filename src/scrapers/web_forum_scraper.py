"""Search-engine news RSS scraper for Sub-Zero / Wolf repair mentions."""

import asyncio
import logging
import re
from typing import Any
from urllib.parse import ParseResult, parse_qs, unquote, urlparse
from xml.etree import ElementTree

import httpx
from bs4 import BeautifulSoup

from src.models import RawPost
from src.scrapers.base import BaseScraper, has_candidate_keywords

LOGGER = logging.getLogger(__name__)
FEEDS = (
    "https://news.google.com/rss/search?q=%22Sub-Zero%22+repair+Denver&hl=en-US&gl=US&ceid=US:en",
    "https://www.bing.com/news/search?q=%22Wolf%22+oven+OR+range+repair+Denver&format=RSS",
    "https://news.google.com/rss/search?q=%22Sub-Zero%22+OR+%22Wolf%22+technician+Colorado&hl=en-US&gl=US&ceid=US:en",
)
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class WebForumScraper(BaseScraper):
    async def fetch_recent(self) -> list[RawPost]:
        headers = {"User-Agent": USER_AGENT}
        async with httpx.AsyncClient(
            headers=headers, timeout=20, follow_redirects=True
        ) as client:
            posts: list[RawPost] = []
            seen: set[str] = set()
            for index, feed_url in enumerate(FEEDS):
                if index:
                    await asyncio.sleep(2)
                try:
                    response = await client.get(feed_url)
                    response.raise_for_status()
                    posts.extend(self._parse_feed(response.content, seen))
                except (httpx.HTTPError, ElementTree.ParseError, ValueError):
                    LOGGER.exception("News RSS fetch failed for %s", feed_url)
            LOGGER.info("Found %d candidates via news RSS", len(posts))
            return posts

    @staticmethod
    def _parse_feed(content: bytes, seen: set[str]) -> list[RawPost]:
        feed = ElementTree.fromstring(content)
        posts: list[RawPost] = []
        for item in feed.iter():
            if item.tag.rsplit("}", 1)[-1] != "item":
                continue
            values: dict[str, Any] = {}
            for element in item:
                values[element.tag.rsplit("}", 1)[-1]] = element
            title_node = values.get("title")
            title = title_node.text.strip() if title_node is not None and title_node.text else ""
            link_node = values.get("link")
            link = link_node.text.strip() if link_node is not None and link_node.text else ""
            description_node = values.get("description")
            description_html = (
                description_node.text
                if description_node is not None and description_node.text
                else ""
            )
            text = BeautifulSoup(description_html, "html.parser").get_text(" ", strip=True)
            if not title or not link:
                continue
            url = _resolve_redirect(link)
            external_id = url
            if external_id in seen:
                continue
            if not has_candidate_keywords(f"{title}\n{text}"):
                continue
            seen.add(external_id)
            posts.append(
                RawPost(
                    source="web_search",
                    external_id=external_id,
                    title=title[:500],
                    text=text[:10000],
                    category="news",
                    url=url,
                )
            )
        return posts


def _resolve_redirect(link: str) -> str:
    parsed: ParseResult = urlparse(link)
    host = parsed.hostname or ""
    query = parse_qs(parsed.query)

    if "google.com" in host and parsed.path.startswith("/rssarticles/"):
        for value in query.get("url", []):
            candidate = unquote(value)
            if candidate.startswith(("http://", "https://")):
                return candidate

    for value in query.get("url", []) + query.get("u", []):
        candidate = unquote(value)
        if candidate.startswith(("http://", "https://")):
            return candidate

    if "news.google.com" in host or "bing.com" in host and parsed.path.startswith("/apiclick.aspx"):
        match = re.search(r"https?://[^&\s]+", unquote(link))
        if match and "news.google.com" not in urlparse(match.group(0)).hostname or "":
            candidate = match.group(0)
            if not urlparse(candidate).hostname:
                return link
            return candidate
    return link
