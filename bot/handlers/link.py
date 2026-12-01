from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from bot import keyboards, texts
from bot.config import settings
from bot.db import crud
from bot.db.session import get_session
from bot.handlers.util import cb_message, cb_too_fast, safe_edit

router = Router(name="link")


def _url(link_code: str) -> str:
    return f"https://t.me/{settings.bot_username}?start={link_code}"


@router.message(F.text == texts.BTN_GET_LINK)
async def show_link(message: Message) -> None:
    async with get_session() as s:
        user = await crud.upsert_user(s, message.from_user)
        user.pending_action = None
        url, active = _url(user.link_code), user.link_active
    await message.answer(texts.link_page(url, active), reply_markup=keyboards.link_page_keyboard(url, active))


@router.callback_query(F.data == "l:t")
async def toggle_link(callback: CallbackQuery) -> None:
    msg = cb_message(callback)
    if msg is None or cb_too_fast(callback.from_user.id):
        await callback.answer()
        return
    async with get_session() as s:
        user = await crud.upsert_user(s, callback.from_user)
        user.link_active = not user.link_active
        url, active = _url(user.link_code), user.link_active
    await safe_edit(msg, texts.link_page(url, active), keyboards.link_page_keyboard(url, active))
    await callback.answer("لینک فعال شد ✅" if active else "لینک موقتاً غیرفعال شد")
