import logging

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ErrorEvent

from bot import texts

logger = logging.getLogger("bat.errors")
router = Router(name="errors")


@router.errors()
async def on_error(event: ErrorEvent, bot: Bot) -> bool:
    # فقط نوع خطا و traceback لاگ می‌شه؛ هیچ متن/اسم کاربری نه
    logger.error("خطای پیش‌بینی‌نشده: %s", type(event.exception).__name__, exc_info=event.exception)
    upd = event.update
    try:
        if upd.callback_query is not None:
            await upd.callback_query.answer(texts.GENERIC_ERROR)
        elif upd.message is not None:
            await bot.send_message(upd.message.chat.id, texts.GENERIC_ERROR)
    except TelegramAPIError:
        pass
    return True
