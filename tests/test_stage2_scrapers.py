import httpx
import pytest

from src.config import Settings
from src.scrapers.facebook_scraper import FacebookScraper
from src.scrapers.houzz_scraper import HouzzScraper
from src.scrapers.nextdoor_scraper import NextdoorScraper
from src.scrapers.web_forum_scraper import _resolve_redirect, WebForumScraper


def _settings(**overrides: str) -> Settings:
    return Settings(
        TELEGRAM_BOT_TOKEN="test-token",
        TELEGRAM_CHAT_ID="test-chat",
        LLM_API_KEY="test-key",
        **overrides,
    )


HOZZ_HTML = """
<html><body>
  <a href="/discussions/abc123-sub-zero-repair">Sub-Zero fridge broken in Denver, any tech?</a>
  <a href="/discussions/def456-kitchen">Painting my kitchen cabinets white</a>
  <a href="https://example.com/discussions/other">Sub-Zero repair elsewhere</a>
</body></html>
"""

NEWS_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title>Local Sub-Zero repair demand grows in Denver</title>
    <link>https://news.google.com/rssarticles/redirect?url=https%3A%2F%2Fexample.com%2Fnews%2Fsubzero-denver</link>
    <description>&lt;p&gt;Technicians report more Sub-Zero service calls.&lt;/p&gt;</description>
  </item>
  <item>
    <title>Sunny weather expected all week</title>
    <link>https://example.com/weather</link>
    <description>No appliance content here.</description>
  </item>
</channel></rss>
"""

FB_HTML = """
<html><body>
  <div data-ft='{"top_level_post_id":"111"}'>
    <a href="/groups/123/permalink/999">Wolf range igniter broken</a>
    Anyone in Denver know a tech who fixes Wolf ranges?
  </div>
  <div data-ft='{"top_level_post_id":"222"}'>
    Happy birthday to my mom!
  </div>
</body></html>
"""

NEXTDOOR_HTML = """
<html><body>
  <div data-post-id="nd-777">
    <a href="/posts/denver/abc">Sub-Zero fridge not cooling, recommend a technician in Denver?</a>
  </div>
  <div data-post-id="nd-888">
    Lost cat near the park.
  </div>
</body></html>
"""


@pytest.mark.asyncio
async def test_houzz_scraper_filters_by_brand_and_geo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=HOZZ_HTML, request=request)

    _factory = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs.pop("headers", None)
        return _factory(transport=httpx.MockTransport(handler), timeout=20)

    monkeypatch.setattr(
        "src.scrapers.houzz_scraper.httpx.AsyncClient", factory
    )
    posts = await HouzzScraper().fetch_recent()

    assert len(posts) == 1
    assert posts[0].external_id == "abc123-sub-zero-repair"
    assert posts[0].url.startswith("https://www.houzz.com/discussions/")


@pytest.mark.asyncio
async def test_web_forum_scraper_parses_feed_and_unwraps_redirects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=NEWS_RSS.encode(), request=request)

    _factory = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs.pop("headers", None)
        return _factory(transport=httpx.MockTransport(handler), timeout=20)

    monkeypatch.setattr(
        "src.scrapers.web_forum_scraper.httpx.AsyncClient", factory
    )
    posts = await WebForumScraper().fetch_recent()

    assert len(posts) == 1
    assert posts[0].source == "web_search"
    assert posts[0].url == "https://example.com/news/subzero-denver"


@pytest.mark.asyncio
async def test_facebook_scraper_skips_without_credentials(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level("INFO"):
        posts = await FacebookScraper(_settings()).fetch_recent()

    assert posts == []
    assert (
        "Facebook scraper skipped (no FB_COOKIES or FB_GROUP_URLS configured)"
        in caplog.text
    )


@pytest.mark.asyncio
async def test_facebook_scraper_parses_group_posts_with_cookies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_cookies: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_cookies.append(request.headers.get("cookie", ""))
        return httpx.Response(200, text=FB_HTML, request=request)

    _factory = httpx.AsyncClient

    def factory(*args, **kwargs):
        return _factory(transport=httpx.MockTransport(handler), timeout=20)

    monkeypatch.setattr(
        "src.scrapers.facebook_scraper.httpx.AsyncClient", factory
    )
    scraper = FacebookScraper(
        _settings(
            FB_COOKIES="c_user=1; xs=2",
            FB_GROUP_URLS="https://www.facebook.com/groups/123",
        )
    )
    posts = await scraper.fetch_recent()

    assert seen_cookies == ["c_user=1; xs=2"]
    assert len(posts) == 1
    assert posts[0].source == "Facebook Group"
    assert posts[0].external_id == "999"


@pytest.mark.asyncio
async def test_nextdoor_scraper_skips_without_cookies(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level("INFO"):
        posts = await NextdoorScraper(_settings()).fetch_recent()

    assert posts == []
    assert "Nextdoor scraper skipped (no NEXTDOOR_COOKIES configured)" in caplog.text


@pytest.mark.asyncio
async def test_nextdoor_scraper_parses_feed_with_cookies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=NEXTDOOR_HTML, request=request)

    _factory = httpx.AsyncClient

    def factory(*args, **kwargs):
        return _factory(transport=httpx.MockTransport(handler), timeout=20)

    monkeypatch.setattr(
        "src.scrapers.nextdoor_scraper.httpx.AsyncClient", factory
    )
    scraper = NextdoorScraper(_settings(NEXTDOOR_COOKIES="session=abc"))
    posts = await scraper.fetch_recent()

    assert len(posts) == 1
    assert posts[0].source == "Nextdoor Denver"
    assert posts[0].external_id == "nd-777"


def test_resolve_redirect_unwraps_google_news_link() -> None:
    wrapped = (
        "https://news.google.com/rssarticles/redirect"
        "?url=https%3A%2F%2Fexample.com%2Fnews%2Fsubzero"
    )
    assert _resolve_redirect(wrapped) == "https://example.com/news/subzero"


def test_resolve_redirect_passes_through_direct_link() -> None:
    assert (
        _resolve_redirect("https://example.com/article")
        == "https://example.com/article"
    )
