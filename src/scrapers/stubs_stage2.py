"""Stage 2 scraper interfaces; implementations are intentionally not included."""

from abc import ABC, abstractmethod

from src.models import RawPost
from src.scrapers.base import BaseScraper


class StageTwoScraper(BaseScraper, ABC):
    """Base interface for future, explicitly configured platform integrations."""

    @abstractmethod
    async def fetch_recent(self) -> list[RawPost]:
        raise NotImplementedError


class FacebookGroupsScraper(StageTwoScraper):
    """Interface placeholder for a permitted Facebook/Apify integration."""


class NextdoorScraper(StageTwoScraper):
    """Interface placeholder for a permitted Nextdoor/Apify integration."""
