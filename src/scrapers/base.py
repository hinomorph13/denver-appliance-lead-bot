"""Shared scraper interface and candidate matching helpers."""

from abc import ABC, abstractmethod
import re

from src.config import (
    BRAND_KEYWORDS,
    GEO_KEYWORDS,
    ISSUE_KEYWORDS,
    WOLF_APPLIANCE_KEYWORDS,
)
from src.models import RawPost


class BaseScraper(ABC):
    @abstractmethod
    async def fetch_recent(self) -> list[RawPost]:
        """Return recent, locally relevant candidate posts."""


def has_candidate_keywords(text: str) -> bool:
    normalized = text.casefold()
    return has_brand_keywords(normalized) and any(
        term in normalized for term in ISSUE_KEYWORDS
    )


def has_brand_keywords(text: str) -> bool:
    normalized = text.casefold()
    sub_zero_match = any(
        term in normalized for term in BRAND_KEYWORDS if term != "wolf"
    )
    wolf_match = re.search(r"\bwolf\b", normalized) is not None and any(
        term in normalized for term in WOLF_APPLIANCE_KEYWORDS
    )
    return sub_zero_match or wolf_match


def has_brand_mention(text: str) -> bool:
    normalized = text.casefold()
    return any(term in normalized for term in BRAND_KEYWORDS if term != "wolf") or (
        re.search(r"\bwolf\b", normalized) is not None
    )


def contains_geo(text: str) -> bool:
    lowered = text.casefold()
    for location in GEO_KEYWORDS:
        if location in {"CO", "303", "720", "983"}:
            if re.search(rf"(?<!\w){re.escape(location.casefold())}(?!\w)", lowered):
                return True
        elif location.casefold() in lowered:
            return True
    return False
