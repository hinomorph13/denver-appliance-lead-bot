"""LLM-based lead classification and extraction."""

import json

from google import genai
from google.genai import types
from openai import AsyncOpenAI
from pydantic import ValidationError

from src.config import Settings
from src.models import FilteredLead, RawPost

SYSTEM_PROMPT = """You classify public posts for a local appliance repair business.
Return exactly one JSON object with these fields:
{
  "is_valid_lead": boolean,
  "confidence": number from 0 to 1,
  "appliance_brand": "Sub-Zero" | "Wolf" | "Both" | "Unknown",
  "issue_summary_ru": "brief Russian summary in 1-2 sentences",
  "detected_location": "specific city/neighborhood or Denver Metro",
  "suggested_reply_en": "short, polite English reply template"
}

Only mark a post valid when a real owner in Denver Metro/Colorado is looking for
repair, diagnosis, or parts with installation, or reporting a real appliance fault
involving Sub-Zero or Wolf. Mark false for used-equipment sales/purchases,
advertising another service, recipes/design discussions without a fault, unrelated
brands, and posts clearly outside Colorado. For Wolf, verify it refers to an
appliance (such as a range, oven, cooktop, stove, refrigerator, or freezer), not a
person, animal, or unrelated product. Do not invent a location or facts. For invalid
posts, provide a concise explanation in issue_summary_ru and an empty suggested_reply_en.
The reply is a suggestion for a human only; do not contact anyone or imply that you
have done so."""


class LLMFilter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        api_key = settings.LLM_API_KEY.get_secret_value()
        if settings.LLM_PROVIDER == "openai":
            self._client: AsyncOpenAI | genai.Client = AsyncOpenAI(api_key=api_key)
        else:
            self._client = genai.Client(api_key=api_key)

    async def classify(self, post: RawPost) -> FilteredLead:
        raw_response = await self._generate_json(post)
        return self._parse_response(raw_response)

    async def close(self) -> None:
        if isinstance(self._client, AsyncOpenAI):
            await self._client.close()
        else:
            await self._client.aio.aclose()

    async def _generate_json(self, post: RawPost) -> str:
        user_content = (
            f"Source/category: {post.source} / {post.category}\n"
            f"Title: {post.title}\n"
            f"Post text: {post.text}\n"
            f"URL: {post.url}"
        )
        if self.settings.LLM_PROVIDER == "openai":
            if not isinstance(self._client, AsyncOpenAI):
                raise TypeError("OpenAI provider is configured with a non-OpenAI client")
            response = await self._client.chat.completions.create(
                model=self.settings.llm_model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                response_format={"type": "json_object"},
                temperature=0,
            )
            content = response.choices[0].message.content
            if content is None:
                raise ValueError("OpenAI returned an empty classification response")
            return content

        if not isinstance(self._client, genai.Client):
            raise TypeError("Gemini provider is configured with a non-Gemini client")
        response = await self._client.aio.models.generate_content(
            model=self.settings.llm_model,
            contents=user_content,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                response_mime_type="application/json",
                temperature=0,
            ),
        )
        if not response.text:
            raise ValueError("Gemini returned an empty classification response")
        return response.text

    @staticmethod
    def _parse_response(content: str) -> FilteredLead:
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as error:
            raise ValueError("LLM returned invalid JSON") from error
        try:
            return FilteredLead.model_validate(payload)
        except (ValidationError, TypeError) as error:
            raise ValueError("LLM JSON does not match the lead response schema") from error
