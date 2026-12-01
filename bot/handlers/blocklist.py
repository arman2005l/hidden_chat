from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from bot import keyboards, texts
from bot.db import crud
from bot.db.session import get_session
from bot.handlers.util import cb_message, cb_too_fast, safe_edit
from bot.security import parse_cb

router = Router(name="blocklist")


def _label(code: str) -> str:
    return f"ناشناس {code}" if code else "کاربر"


async def _items(session, user_id: int):
    return [(b.id, _label(b.last_anon_code)) for b in await crud.list_blocks(session, user_id)]


@router.message(F.text == texts.BTN_BLOCKLIST)
async def show_blocklist(message: Message) -> None:
    async with get_session() as s:
        user = await crud.upsert_user(s, message.from_user)
        user.pending_action = None
        items = await _items(s, user.id)
    if not items:
        await message.answer(texts.BLOCKLIST_EMPTY)
    else:
        await message.answer(texts.blocklist_header(len(items)), reply_markup=keyboards.blocklist_keyboard(items))


@router.callback_query(F.data.startswith("bl:u:"))
async def unblock(callback: CallbackQuery) -> None:
    msg = cb_message(callback)
    nums = parse_cb(callback.data, "bl:u")
    if msg is None or nums is None or cb_too_fast(callback.from_user.id):
        await callback.answer()
        return
    async with get_session() as s:
        await crud.remove_block(s, callback.from_user.id, nums[0])
        items = await _items(s, callback.from_user.id)
    if not items:
        await safe_edit(msg, texts.BLOCKLIST_EMPTY)
    else:
        await safe_edit(msg, texts.blocklist_header(len(items)), keyboards.blocklist_keyboard(items))
    await callback.answer(texts.NEUTRAL_OK)
