from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message

from bot.ratelimit import callback_cooldown


def cb_message(callback: CallbackQuery) -> Message | None:
    m = callback.message
    return m if isinstance(m, Message) else None


def cb_too_fast(user_id: int, seconds: float = 0.4) -> bool:
    """ضد اسپم دکمه‌ها."""
    if callback_cooldown.remaining(user_id, seconds) > 0:
        return True
    callback_cooldown.hit(user_id)
    return False


async def safe_edit(message: Message, text: str, reply_markup=None) -> None:
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except TelegramAPIError:
        pass
