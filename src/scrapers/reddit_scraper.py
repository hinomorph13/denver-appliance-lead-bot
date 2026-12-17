"""Reddit new-post scraper using OAuth or public JSON endpoints."""

import asyncio
import logging
import re
from typing import Any
from xml.etree import ElementTree

import httpx
from bs4 import BeautifulSoup

from src.config import (
    GEO_KEYWORDS,
    LOCAL_SUBREDDITS,
    SPECIALTY_SUBREDDITS,
    Settings,
)
from src.models import RawPost
from src.scrapers.base import BaseScraper, has_candidate_keywords

LOGGER = logging.getLogger(__name__)
REDDIT_API = "https://oauth.reddit.com"
REDDIT_PUBLIC = "https://www.reddit.com"


def _contains_geo(text: str) -> bool:
    lowered = text.casefold()
    for location in GEO_KEYWORDS:
        if location in {"CO", "303", "720", "983"}:
            if re.search(rf"(?<!\w){re.escape(location.casefold())}(?!\w)", lowered):
                return True
        elif location.casefold() in lowered:
            return True
    return False


class RedditScraper(BaseScraper):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def fetch_recent(self) -> list[RawPost]:
        headers = {"User-Agent": self.settings.REDDIT_USER_AGENT}
        async with httpx.AsyncClient(
            headers=headers, timeout=20, follow_redirects=True
        ) as client:
            access_token = await self._get_access_token(client)
            subreddits = (*LOCAL_SUBREDDITS, *SPECIALTY_SUBREDDITS)
            posts: list[RawPost] = []
            for index, subreddit in enumerate(subreddits):
                if index:
                    await asyncio.sleep(1.5)
                try:
                    posts.extend(
                        await self._fetch_subreddit(client, subreddit, access_token)
                    )
                except Exception:
                    LOGGER.exception("Failed to fetch Reddit r/%s", subreddit)
            return posts

    async def _get_access_token(self, client: httpx.AsyncClient) -> str | None:
        if not self.settings.REDDIT_CLIENT_ID:
            return None
        if self.settings.REDDIT_CLIENT_SECRET is None:
            raise ValueError("Reddit client secret is required with client ID")
        response = await client.post(
            "https://www.reddit.com/api/v1/access_token",
            auth=(
                self.settings.REDDIT_CLIENT_ID,
                self.settings.REDDIT_CLIENT_SECRET.get_secret_value(),
            ),
            data={"grant_type": "client_credentials"},
        )
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            raise ValueError("Reddit OAuth response did not contain an access token")
        return token

    async def _fetch_subreddit(
        self,
        client: httpx.AsyncClient,
        subreddit: str,
        access_token: str | None,
    ) -> list[RawPost]:
        headers: dict[str, str] = {}
        base_url = REDDIT_PUBLIC
        if access_token:
            base_url = REDDIT_API
            headers["Authorization"] = f"Bearer {access_token}"
        try:
            response = await client.get(
                f"{base_url}/r/{subreddit}/new.json",
                params={"limit": 50},
                headers=headers,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            if access_token is None and error.response.status_code == 403:
                LOGGER.warning(
                    "Reddit JSON endpoint returned 403 for r/%s; trying RSS",
                    subreddit,
                )
                return await self._fetch_subreddit_rss(client, subreddit)
            raise
        payload: dict[str, Any] = response.json()
        children = payload.get("data", {}).get("children", [])
        if not isinstance(children, list):
            raise ValueError(f"Unexpected Reddit response for r/{subreddit}")

        posts: list[RawPost] = []
        is_specialty = subreddit in SPECIALTY_SUBREDDITS
        for item in children:
            data = item.get("data", {}) if isinstance(item, dict) else {}
            if not isinstance(data, dict):
                continue
            title = str(data.get("title", ""))
            text = str(data.get("selftext", ""))
            combined = f"{title}\n{text}"
            if not has_candidate_keywords(combined):
                continue
            if is_specialty and not _contains_geo(combined):
                continue
            post_id = data.get("id")
            permalink = data.get("permalink")
            if not isinstance(post_id, str) or not isinstance(permalink, str):
                continue
            posts.append(
                RawPost(
                    source="reddit",
                    external_id=post_id,
                    title=title,
                    text=text,
                    category=subreddit,
                    url=f"https://www.reddit.com{permalink}",
                )
            )
        LOGGER.info("Found %d candidates in r/%s", len(posts), subreddit)
        return posts

    async def _fetch_subreddit_rss(
        self, client: httpx.AsyncClient, subreddit: str
    ) -> list[RawPost]:
        response = await client.get(f"{REDDIT_PUBLIC}/r/{subreddit}/new/.rss")
        response.raise_for_status()
        try:
            feed = ElementTree.fromstring(response.content)
        except ElementTree.ParseError as error:
            raise ValueError(f"Invalid Reddit RSS feed for r/{subreddit}") from error

        posts: list[RawPost] = []
        is_specialty = subreddit in SPECIALTY_SUBREDDITS
        for entry in feed.iter():
            if entry.tag.rsplit("}", 1)[-1] != "entry":
                continue
            entry_values = {
                element.tag.rsplit("}", 1)[-1]: element
                for element in entry.iter()
                if element is not entry
            }
            title_element = entry_values.get("title")
            title = title_element.text.strip() if title_element and title_element.text else ""
            content_element = entry_values.get("content")
            content_html = (
                content_element.text
                if content_element is not None and content_element.text
                else ""
            )
            text = BeautifulSoup(content_html, "html.parser").get_text(" ", strip=True)
            combined = f"{title}\n{text}"
            if not has_candidate_keywords(combined):
                continue
            if is_specialty and not _contains_geo(combined):
                continue

            link_element = entry_values.get("link")
            url = link_element.get("href") if link_element is not None else None
            id_element = entry_values.get("id")
            entry_id = id_element.text.strip() if id_element and id_element.text else ""
            id_match = re.search(r"t3_([a-z0-9]+)", entry_id, re.IGNORECASE)
            if id_match:
                external_id = id_match.group(1)
            elif isinstance(url, str):
                permalink_match = re.search(r"/comments/([^/]+)/", url)
                if not permalink_match:
                    continue
                external_id = permalink_match.group(1)
            else:
                continue
            if not isinstance(url, str) or not url.startswith("https://www.reddit.com/"):
                continue
            posts.append(
                RawPost(
                    source="reddit",
                    external_id=external_id,
                    title=title,
                    text=text,
                    category=subreddit,
                    url=url,
                )
            )
        LOGGER.info("Found %d candidates in Reddit RSS r/%s", len(posts), subreddit)
        return posts
