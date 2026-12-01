from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery

from bot import texts
from bot.db import crud
from bot.db.session import get_session
from bot.handlers.util import cb_message, safe_edit

router = Router(name="common")


@router.callback_query(F.data == "x:c")
async def cancel_flow(callback: CallbackQuery) -> None:
    """لغو حالت پاسخ/ارسال (مقصد فعال و مرحله‌ی در انتظار پاک می‌شن)."""
    async with get_session() as s:
        await crud.set_active(s, callback.from_user.id, None, None)
        await crud.set_pending(s, callback.from_user.id, None)
    msg = cb_message(callback)
    if msg is not None:
        await safe_edit(msg, texts.CANCELLED)
    await callback.answer()


@router.callback_query(F.data == "x:d")
async def delete_this(callback: CallbackQuery) -> None:
    """حذف پیام ابزاری (مثل پیام مشاهده‌ی مخاطب) توسط خودِ کاربر."""
    msg = cb_message(callback)
    if msg is not None:
        try:
            await msg.delete()
        except TelegramAPIError:
            pass
    await callback.answer()
