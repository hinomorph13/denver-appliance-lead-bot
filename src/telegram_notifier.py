"""Telegram notifications for validated leads."""

from html import escape

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from src.config import Settings
from src.models import FilteredLead, RawPost


class TelegramNotifier:
    def __init__(self, settings: Settings) -> None:
        self.chat_id = settings.TELEGRAM_CHAT_ID
        self.bot = Bot(
            token=settings.TELEGRAM_BOT_TOKEN.get_secret_value(),
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )

    async def send_lead(self, post: RawPost, lead: FilteredLead) -> None:
        source = (
            f"Reddit (r/{post.category})"
            if post.source == "reddit"
            else "Craigslist Denver"
        )
        original_text = f"{post.title}\n{post.text}".strip()[:500]
        message = (
            f"<b>Источник:</b> {escape(source)}\n"
            f"<b>Бренд:</b> {escape(lead.appliance_brand)}\n"
            f"<b>Локация:</b> {escape(lead.detected_location)}\n"
            f"<b>Суть проблемы:</b> {escape(lead.issue_summary_ru)}\n"
            f"<b>Оригинальный текст:</b>\n{escape(original_text)}\n"
            f"<b>Шаблон ответа (EN):</b>\n"
            f"<code>{escape(lead.suggested_reply_en)}</code>"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Открыть пост ↗", url=post.url)]
            ]
        )
        await self.bot.send_message(
            chat_id=self.chat_id,
            text=message,
            reply_markup=keyboard,
        )

    async def close(self) -> None:
        await self.bot.session.close()
