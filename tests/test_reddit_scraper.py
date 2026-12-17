import httpx
import pytest

from src.config import Settings
from src.scrapers.reddit_scraper import RedditScraper


RSS_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>t3_post123</id>
    <title>Wolf oven is not heating</title>
    <link href="https://www.reddit.com/r/Denver/comments/post123/example/"/>
    <content type="html">Can anyone recommend a technician in Denver?</content>
  </entry>
</feed>
"""


def _settings(**overrides: str) -> Settings:
    return Settings(
        TELEGRAM_BOT_TOKEN="test-token",
        TELEGRAM_CHAT_ID="test-chat",
        LLM_API_KEY="test-key",
        **overrides,
    )


@pytest.mark.asyncio
async def test_public_json_403_falls_back_to_rss() -> None:
    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        if request.url.path.endswith("/new.json"):
            return httpx.Response(403, request=request)
        return httpx.Response(200, text=RSS_FEED, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        posts = await RedditScraper(_settings())._fetch_subreddit(
            client,
            "Denver",
            access_token=None,
        )

    assert requested_paths == ["/r/Denver/new.json", "/r/Denver/new/.rss"]
    assert len(posts) == 1
    assert posts[0].external_id == "post123"
    assert posts[0].text == "Can anyone recommend a technician in Denver?"


@pytest.mark.asyncio
async def test_oauth_json_403_does_not_use_public_rss() -> None:
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(403, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await RedditScraper(_settings())._fetch_subreddit(
                client,
                "Denver",
                access_token="token",
            )

    assert len(requested_urls) == 1
    assert requested_urls[0].startswith("https://oauth.reddit.com/")
