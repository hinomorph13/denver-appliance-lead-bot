"""Application settings and lead-matching vocabulary."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BRAND_KEYWORDS: tuple[str, ...] = ("sub-zero", "subzero", "sub zero", "wolf")
WOLF_APPLIANCE_KEYWORDS: tuple[str, ...] = (
    "range",
    "oven",
    "cooktop",
    "stove",
    "fridge",
    "refrigerator",
    "freezer",
    "wine cooler",
    "appliance",
)
ISSUE_KEYWORDS: tuple[str, ...] = (
    "repair",
    "fix",
    "broken",
    "not cooling",
    "not heating",
    "error",
    "code",
    "leaking",
    "igniter",
    "service",
    "tech",
    "technician",
    "specialist",
    "recommend",
    "recommendation",
    "anyone know",
)
GEO_KEYWORDS: tuple[str, ...] = (
    "Denver",
    "Colorado",
    "CO",
    "303",
    "720",
    "983",
    "Aurora",
    "Lakewood",
    "Littleton",
    "Centennial",
    "Highlands Ranch",
    "Greenwood Village",
    "Cherry Hills",
    "Cherry Creek",
    "Englewood",
    "Arvada",
    "Westminster",
    "Thornton",
    "Broomfield",
    "Golden",
    "Boulder",
    "Parker",
    "Castle Rock",
)
LOCAL_SUBREDDITS: tuple[str, ...] = (
    "Denver",
    "Colorado",
    "boulder",
    "Littleton",
    "AuroraCO",
)
SPECIALTY_SUBREDDITS: tuple[str, ...] = ("Appliances", "Cooking", "LuxuryHomes")


class Settings(BaseSettings):
    """Validated environment-backed settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    TELEGRAM_BOT_TOKEN: SecretStr
    TELEGRAM_CHAT_ID: str
    LLM_PROVIDER: Literal["openai", "gemini"] = "openai"
    LLM_API_KEY: SecretStr
    LLM_MODEL: str | None = None
    REDDIT_CLIENT_ID: str | None = None
    REDDIT_CLIENT_SECRET: SecretStr | None = None
    REDDIT_USER_AGENT: str = "DenverApplianceLeadBot/1.0 (public lead monitoring)"
    CHECK_INTERVAL_MINUTES: int = Field(default=10, gt=0)
    DB_PATH: Path = Path("data/leads.db")
    ENABLE_HOUZZ: bool = True
    ENABLE_WEB_SEARCH: bool = True
    FB_COOKIES: str = ""
    FB_GROUP_URLS: str = ""
    NEXTDOOR_COOKIES: str = ""

    @model_validator(mode="after")
    def validate_reddit_credentials(self) -> "Settings":
        has_client_id = bool(self.REDDIT_CLIENT_ID)
        has_client_secret = bool(
            self.REDDIT_CLIENT_SECRET
            and self.REDDIT_CLIENT_SECRET.get_secret_value()
        )
        if has_client_id != has_client_secret:
            raise ValueError(
                "REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET must both be set or both be empty"
            )
        if not self.TELEGRAM_BOT_TOKEN.get_secret_value():
            raise ValueError("TELEGRAM_BOT_TOKEN must not be empty")
        if not self.TELEGRAM_CHAT_ID.strip():
            raise ValueError("TELEGRAM_CHAT_ID must not be empty")
        if not self.LLM_API_KEY.get_secret_value():
            raise ValueError("LLM_API_KEY must not be empty")
        return self

    @property
    def llm_model(self) -> str:
        if self.LLM_MODEL:
            return self.LLM_MODEL
        return "gpt-4o-mini" if self.LLM_PROVIDER == "openai" else "gemini-3.5-flash-lite"
