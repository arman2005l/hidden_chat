"""دسترسی ویژه: /unlock ‏/lock ‏/who و دکمه‌ی «مشاهده مخاطب». هیچ ردپایی برای کاربر عادی نیست."""
import re

from aiogram import F, Router
from aiogram.filters import BaseFilter, Command, CommandObject
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message, ReplyParameters

from bot import delivery, keyboards, texts
from bot.config import settings
from bot.db import crud
from bot.db.session import get_session
from bot.handlers.util import cb_message, cb_too_fast
from bot.ratelimit import unlock_cooldown
from bot.security import UnlockResult, parse_cb, try_unlock

router = Router(name="special")


class SpecialFilter(BaseFilter):
    """فقط برای کاربر ویژه match می‌شه؛ برای بقیه دستور مثل یه دستور ناشناخته رفتار می‌کنه."""

    async def __call__(self, event: Message) -> bool:
        if event.from_user is None:
            return False
        async with get_session() as s:
            u = await crud.get_user(s, event.from_user.id)
            return bool(u and u.is_special)


async def _temp_reply(message: Message, text: str, delay: float = 8.0) -> None:
    try:
        m = await message.answer(text)
        delivery.schedule_delete(message.bot, m.chat.id, m.message_id, delay)
    except TelegramAPIError:
        pass


@router.message(Command("unlock"))
async def cmd_unlock(message: Message, command: CommandObject) -> None:
    uid = message.from_user.id
    try:  # کلید نباید توی چت بمونه
        await message.delete()
    except TelegramAPIError:
        pass
    if unlock_cooldown.remaining(uid, 2.0) > 0:
        return
    unlock_cooldown.hit(uid)
    arg = (command.args or "").strip()
    if not arg:
        await _temp_reply(message, texts.UNLOCK_WRONG)
        return
    async with get_session() as s:
        user = await crud.upsert_user(s, message.from_user)
        result = await try_unlock(s, user, arg, settings.special_access_key)
    text = {
        UnlockResult.OK: texts.UNLOCK_SUCCESS,
        UnlockResult.ALREADY: texts.UNLOCK_ALREADY,
        UnlockResult.LOCKED: texts.UNLOCK_LOCKED,
        UnlockResult.WRONG: texts.UNLOCK_WRONG,
    }[result]
    await _temp_reply(message, text)


@router.message(Command("lock"), SpecialFilter())
async def cmd_lock(message: Message) -> None:
    async with get_session() as s:
        user = await crud.get_user(s, message.from_user.id)
        if user:
            user.is_special = False
    try:
        await message.delete()
    except TelegramAPIError:
        pass
    await _temp_reply(message, texts.LOCK_DONE)


async def reveal(bot, user_id: int, conv_id: int, reply_to: int | None) -> bool:
    """هویت فرستنده رو فقط برای owner دارای دسترسی ویژه نشون می‌ده (شرط‌ها در لحظه‌ی عمل چک می‌شن)."""
    async with get_session() as s:
        user = await crud.get_user(s, user_id)
        conv = await crud.get_member_conv(s, user_id, conv_id)
        if user is None or not user.is_special or conv is None or conv.owner_id != user_id:
            return False
        stranger = await crud.get_user(s, conv.stranger_id)
        if stranger is None:
            return False
        count = await crud.count_messages(s, conv.id)
        first_at = await crud.first_message_time(s, conv.id)
        info = (stranger.first_name, stranger.username, stranger.id)
        conv_pk = conv.id
    when = first_at.strftime("%Y-%m-%d %H:%M UTC") if first_at else "—"
    m = await bot.send_message(
        user_id,
        texts.contact_revealed(info[0], info[1], info[2], when, count),
        reply_parameters=ReplyParameters(message_id=reply_to, allow_sending_without_reply=True) if reply_to else None,
        reply_markup=keyboards.reveal_keyboard(),
        protect_content=True,
    )
    async with get_session() as s:
        await crud.add_ref(s, message_id=None, conv_id=conv_pk, chat_id=user_id,
                           tg_message_id=m.message_id, role="reveal")
    return True


@router.callback_query(F.data.startswith("m:k:"))
async def cb_contact(callback: CallbackQuery) -> None:
    msg = cb_message(callback)
    nums = parse_cb(callback.data, "m:k")
    if msg is None or nums is None or cb_too_fast(callback.from_user.id):
        await callback.answer()
        return
    try:
        await reveal(callback.bot, callback.from_user.id, nums[0], msg.message_id)
    except TelegramAPIError:
        pass
    await callback.answer()  # پاسخ همیشه خنثیه؛ برای کاربر عادی هیچ نشانه‌ای نیست


@router.message(Command("who"), SpecialFilter())
async def cmd_who(message: Message) -> None:
    reply = message.reply_to_message
    try:
        await message.delete()
    except TelegramAPIError:
        pass
    if reply is None:
        return
    async with get_session() as s:
        ref = await crud.find_ref(s, message.from_user.id, reply.message_id)
        conv_id = ref.conversation_id if ref else None
    if conv_id:
        try:
            await reveal(message.bot, message.from_user.id, conv_id, reply.message_id)
        except TelegramAPIError:
            pass
