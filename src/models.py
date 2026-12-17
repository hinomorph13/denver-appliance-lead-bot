"""Validated data models shared by scrapers and processing modules."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RawPost(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    source: str
    external_id: str
    title: str
    text: str = ""
    category: str
    url: str

    @field_validator("url")
    @classmethod
    def validate_http_url(cls, value: str) -> str:
        if not value.startswith(("https://", "http://")):
            raise ValueError("Post URL must use HTTP or HTTPS")
        return value


class FilteredLead(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    is_valid_lead: bool
    confidence: float = Field(ge=0, le=1)
    appliance_brand: Literal["Sub-Zero", "Wolf", "Both", "Unknown"]
    issue_summary_ru: str = Field(max_length=500)
    detected_location: str = Field(max_length=120)
    suggested_reply_en: str = Field(max_length=1000)
