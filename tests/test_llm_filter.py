import json

import pytest

from src.config import Settings
from src.llm_filter import LLMFilter
from src.models import RawPost


class MockLLMFilter(LLMFilter):
    def __init__(self, settings: Settings, response: str) -> None:
        self.settings = settings
        self.response = response

    async def _generate_json(self, post: RawPost) -> str:
        return self.response


def _settings() -> Settings:
    return Settings(
        TELEGRAM_BOT_TOKEN="test-token",
        TELEGRAM_CHAT_ID="test-chat",
        LLM_API_KEY="test-key",
    )


def _response(is_valid_lead: bool) -> str:
    return json.dumps(
        {
            "is_valid_lead": is_valid_lead,
            "confidence": 0.96,
            "appliance_brand": "Wolf",
            "issue_summary_ru": "Неисправна духовка Wolf.",
            "detected_location": "Denver",
            "suggested_reply_en": (
                "We can help diagnose your Wolf oven. Please contact our service team."
                if is_valid_lead
                else ""
            ),
        }
    )


@pytest.mark.asyncio
async def test_classify_parses_valid_json_response() -> None:
    classifier = MockLLMFilter(_settings(), _response(True))
    post = RawPost(
        source="reddit",
        external_id="post-1",
        title="Wolf oven not heating",
        text="Can anyone recommend a technician in Denver?",
        category="Denver",
        url="https://www.reddit.com/r/Denver/comments/post-1/",
    )

    result = await classifier.classify(post)

    assert result.is_valid_lead is True
    assert result.appliance_brand == "Wolf"
    assert result.detected_location == "Denver"


@pytest.mark.asyncio
async def test_classify_preserves_llm_rejection_of_false_positive() -> None:
    classifier = MockLLMFilter(_settings(), _response(False))
    post = RawPost(
        source="reddit",
        external_id="post-2",
        title="Wolf range for sale",
        text="Used appliance, pickup only.",
        category="Denver",
        url="https://www.reddit.com/r/Denver/comments/post-2/",
    )

    result = await classifier.classify(post)

    assert result.is_valid_lead is False
    assert result.suggested_reply_en == ""


def test_parse_response_rejects_malformed_json() -> None:
    with pytest.raises(ValueError, match="invalid JSON"):
        LLMFilter._parse_response("{not-json")


def test_parse_response_rejects_invalid_schema() -> None:
    with pytest.raises(ValueError, match="does not match"):
        LLMFilter._parse_response('{"is_valid_lead": true}')
