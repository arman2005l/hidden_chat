"""پاک‌کردن چت (فقط از چت خودم)، /del (حذف از دو طرف) و حذف کامل گفتگو."""
from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from bot import delivery, keyboards, texts
from bot.db import crud
from bot.db.models import Message as DbMessage
from bot.db.session import get_session
from bot.handlers.util import cb_message, cb_too_fast, safe_edit
from bot.security import parse_cb

router = Router(name="privacy")


async def _try_delete(message: Message) -> None:
    try:
        await message.delete()
    except TelegramAPIError:
        pass


@router.message(Command("del"))
async def cmd_del(message: Message) -> None:
    uid = message.from_user.id
    reply = message.reply_to_message
    by_chat: dict[int, list[int]] = {}
    ok = False
    if reply is not None:
        async with get_session() as s:
            ref = await crud.find_ref(s, uid, reply.message_id)
            msg = await s.get(DbMessage, ref.message_id) if ref and ref.message_id else None
            if ref and ref.role == "own" and msg and msg.sender_id == uid:
                refs = await crud.refs_for_message(s, msg.id)
                for r in refs:
                    by_chat.setdefault(r.chat_id, []).append(r.tg_message_id)
                    if r.role == "card":
                        if await crud.get_card_state(s, r.chat_id, r.conversation_id) == r.tg_message_id:
                            await crud.set_card_state(s, r.chat_id, r.conversation_id, None)
                await crud.delete_message_rows(s, msg.id)
                ok = True
    for chat_id, ids in by_chat.items():
        await delivery.delete_many(message.bot, chat_id, ids)
    await _try_delete(message)
    if not ok:
        try:
            m = await message.answer(texts.DEL_FAILED if reply is not None else texts.DEL_DONE_HINT)
            delivery.schedule_delete(message.bot, m.chat.id, m.message_id, 6)
        except TelegramAPIError:
            pass


# ── پاک کردن چت (فقط از چت خودم) ──
@router.callback_query(F.data.startswith("m:c:"))
async def clear_ask(callback: CallbackQuery) -> None:
    msg = cb_message(callback)
    nums = parse_cb(callback.data, "m:c")
    if msg is None or nums is None or cb_too_fast(callback.from_user.id):
        await callback.answer()
        return
    async with get_session() as s:
        conv = await crud.get_member_conv(s, callback.from_user.id, nums[0])
    if conv is None:
        await callback.answer()
        return
    try:
        await msg.edit_reply_markup(reply_markup=keyboards.confirm_clear_keyboard(conv.id))
    except TelegramAPIError:
        pass
    await callback.answer(texts.CLEAR_CONFIRM_TOAST)


@router.callback_query(F.data.startswith("m:cn:"))
async def clear_cancel(callback: CallbackQuery) -> None:
    msg = cb_message(callback)
    nums = parse_cb(callback.data, "m:cn")
    if msg is None or nums is None or cb_too_fast(callback.from_user.id):
        await callback.answer()
        return
    async with get_session() as s:
        conv = await crud.get_member_conv(s, callback.from_user.id, nums[0])
        user = await crud.get_user(s, callback.from_user.id)
        show = bool(conv and user and conv.owner_id == user.id and user.is_special)
    if conv is not None:
        try:
            await msg.edit_reply_markup(reply_markup=keyboards.card_keyboard(conv.id, show))
        except TelegramAPIError:
            pass
    await callback.answer()


@router.callback_query(F.data.startswith("m:cy:"))
async def clear_do(callback: CallbackQuery) -> None:
    nums = parse_cb(callback.data, "m:cy")
    uid = callback.from_user.id
    if nums is None or cb_too_fast(uid):
        await callback.answer()
        return
    async with get_session() as s:
        conv = await crud.get_member_conv(s, uid, nums[0])
        if conv is None:
            await callback.answer()
            return
        ids = [r.tg_message_id for r in await crud.refs_for_chat_conv(s, uid, conv.id)]
        await crud.clear_chat_state(s, uid, conv.id)
    await callback.answer(texts.CHAT_CLEARED, show_alert=True)
    await delivery.delete_many(callback.bot, uid, ids)


# ── حذف کامل گفتگو از دو طرف ──
@router.callback_query(F.data.startswith("p:w:"))
async def wipe_ask(callback: CallbackQuery) -> None:
    msg = cb_message(callback)
    nums = parse_cb(callback.data, "p:w")
    if msg is None or nums is None or cb_too_fast(callback.from_user.id):
        await callback.answer()
        return
    async with get_session() as s:
        conv = await crud.get_member_conv(s, callback.from_user.id, nums[0])
    if conv is not None:
        await safe_edit(msg, texts.WIPE_CONFIRM, keyboards.wipe_confirm_keyboard(conv.id))
    await callback.answer()


@router.callback_query(F.data.startswith("p:wy:"))
async def wipe_do(callback: CallbackQuery) -> None:
    msg = cb_message(callback)
    nums = parse_cb(callback.data, "p:wy")
    uid = callback.from_user.id
    if msg is None or nums is None or cb_too_fast(uid):
        await callback.answer()
        return
    by_chat: dict[int, list[int]] = {}
    other = None
    async with get_session() as s:
        conv = await crud.get_member_conv(s, uid, nums[0])
        if conv is None:
            await callback.answer()
            return
        other = conv.stranger_id if uid == conv.owner_id else conv.owner_id
        for r in await crud.refs_for_conv(s, conv.id):
            by_chat.setdefault(r.chat_id, []).append(r.tg_message_id)
        await crud.wipe_conversation(s, conv.id)
    for chat_id, ids in by_chat.items():
        await delivery.delete_many(callback.bot, chat_id, ids)
    if other:
        try:
            m = await callback.bot.send_message(other, texts.CONV_CLOSED_NOTICE)
            delivery.schedule_delete(callback.bot, other, m.message_id, 30)
        except TelegramAPIError:
            pass
    await safe_edit(msg, texts.WIPE_DONE, keyboards.back_keyboard())
    await callback.answer()
