from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from bot import keyboards, texts
from bot.db import crud
from bot.db.session import get_session
from bot.handlers.util import cb_message, cb_too_fast, safe_edit

router = Router(name="settings")


async def _labels(session, user_id: int) -> list[tuple[int, str, int]]:
    """(conv_id, برچسب بدون هیچ اسمی از فرستنده ناشناس, تعداد پیام)."""
    out = []
    for conv in await crud.list_user_conversations(session, user_id):
        if conv.owner_id == user_id:
            label = f"ناشناس {conv.anon_code}"
        else:
            owner = await crud.get_user(session, conv.owner_id)
            label = (owner.first_name if owner and owner.first_name else "گفتگو")
        out.append((conv.id, label, await crud.count_messages(session, conv.id)))
    return out


async def _page(user_id: int) -> str:
    async with get_session() as s:
        user = await crud.get_user(s, user_id)
        return texts.settings_page(bool(user.is_special), bool(user.link_active))


@router.message(F.text == texts.BTN_SETTINGS)
async def show_settings(message: Message) -> None:
    async with get_session() as s:
        user = await crud.upsert_user(s, message.from_user)
        user.pending_action = None
        text = texts.settings_page(bool(user.is_special), bool(user.link_active))
    await message.answer(text, reply_markup=keyboards.settings_keyboard())


@router.callback_query(F.data.in_({"s:act", "s:wipe", "s:help", "s:back"}))
async def settings_nav(callback: CallbackQuery) -> None:
    msg = cb_message(callback)
    if msg is None or cb_too_fast(callback.from_user.id):
        await callback.answer()
        return
    uid = callback.from_user.id
    if callback.data == "s:back":
        await safe_edit(msg, await _page(uid), keyboards.settings_keyboard())
    elif callback.data == "s:help":
        await safe_edit(msg, texts.HELP, keyboards.back_keyboard())
    else:
        async with get_session() as s:
            items = await _labels(s, uid)
        if callback.data == "s:act":
            if not items:
                await safe_edit(msg, texts.ACTIVITY_EMPTY, keyboards.back_keyboard())
            else:
                lines = ["📊 فعالیت‌های من", ""] + [f"• {label} — {n} پیام" for _, label, n in items]
                await safe_edit(msg, "\n".join(lines), keyboards.back_keyboard())
        else:  # s:wipe
            if not items:
                await safe_edit(msg, texts.ACTIVITY_EMPTY, keyboards.back_keyboard())
            else:
                await safe_edit(
                    msg, texts.WIPE_PICK,
                    keyboards.wipe_pick_keyboard([(cid, label) for cid, label, _ in items]),
                )
    await callback.answer()
