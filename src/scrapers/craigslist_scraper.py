"""Craigslist Denver search scraper with sequential, polite requests."""

import asyncio
import logging
import re
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from src.models import RawPost
from src.scrapers.base import BaseScraper, has_brand_mention, has_candidate_keywords

LOGGER = logging.getLogger(__name__)
SEARCH_TERMS = ("Sub-Zero", "Subzero", "Wolf")
SECTIONS = ("bbb", "wan")
SEARCH_URL = "https://denver.craigslist.org/search"
CRAWLER_USER_AGENT = (
    "Mozilla/5.0 (compatible; DenverApplianceLeadBot/1.0; "
    "+https://www.craigslist.org/about/help)"
)


class CraigslistScraper(BaseScraper):
    async def fetch_recent(self) -> list[RawPost]:
        headers = {"User-Agent": CRAWLER_USER_AGENT}
        async with httpx.AsyncClient(
            headers=headers, timeout=20, follow_redirects=True
        ) as client:
            posts: list[RawPost] = []
            seen_this_scan: set[str] = set()
            for index, (section, term) in enumerate(
                (section, term) for section in SECTIONS for term in SEARCH_TERMS
            ):
                if index:
                    await asyncio.sleep(2)
                try:
                    response = await client.get(
                        f"{SEARCH_URL}/{section}/",
                        params={"query": term, "sort": "date"},
                    )
                    response.raise_for_status()
                except httpx.HTTPError:
                    LOGGER.exception(
                        "Craigslist search failed for %r in section %s",
                        term,
                        section,
                    )
                    continue
                for listing in self._parse_results(response.text):
                    if listing.external_id in seen_this_scan:
                        continue
                    if not has_brand_mention(listing.title):
                        continue
                    await asyncio.sleep(2)
                    try:
                        detail_response = await client.get(listing.url)
                        detail_response.raise_for_status()
                    except httpx.HTTPError:
                        LOGGER.exception(
                            "Craigslist detail fetch failed for listing %s",
                            listing.external_id,
                        )
                        continue
                    body = self._parse_detail(detail_response.text)
                    post = listing.model_copy(update={"text": body, "category": section})
                    if has_candidate_keywords(f"{post.title}\n{body}"):
                        seen_this_scan.add(post.external_id)
                        posts.append(post)
            LOGGER.info("Found %d candidates on Craigslist Denver", len(posts))
            return posts

    @staticmethod
    def _parse_results(html: str) -> list[RawPost]:
        soup = BeautifulSoup(html, "html.parser")
        results: list[RawPost] = []
        for row in soup.select(
            "li.cl-static-search-result, li.result-row, .cl-search-result"
        ):
            link = row.select_one("a[href]")
            if link is None:
                continue
            href = link.get("href")
            if not isinstance(href, str):
                continue
            url = urljoin("https://denver.craigslist.org", href)
            parsed_url = urlparse(url)
            if (
                parsed_url.scheme != "https"
                or parsed_url.hostname != "denver.craigslist.org"
            ):
                continue
            title_node = row.select_one(".title, .posting-title, a")
            title = title_node.get_text(" ", strip=True) if title_node else ""
            if not title:
                continue
            data_id = row.get("data-pid") or row.get("id")
            match = re.search(r"/(\d+)\.html(?:$|\?)", urlparse(url).path)
            external_id = str(data_id) if data_id else (match.group(1) if match else url)
            results.append(
                RawPost(
                    source="craigslist",
                    external_id=external_id,
                    title=title,
                    category="",
                    url=url,
                )
            )
        return results

    @staticmethod
    def _parse_detail(html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        body = soup.select_one("#postingbody, .postingbody")
        if body is None:
            return ""
        qr_code = body.select_one(".print-information")
        if qr_code is not None:
            qr_code.decompose()
        return body.get_text(" ", strip=True)[:10000]
