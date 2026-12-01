"""هسته‌ی پیام‌رسانی: پاسخ، بلاک، دیدم، ارسال بدون لینک و هندلر عمومیِ پیام‌ها (باید آخرین هندلر پیام باشه)."""
import asyncio
import datetime
import logging
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from bot import delivery, keyboards, routing, texts
from bot.config import settings
from bot.db import crud
from bot.db.models import utcnow
from bot.db.session import get_session
from bot.delivery import Status
from bot.handlers.util import cb_message, cb_too_fast
from bot.ratelimit import message_cooldown, warn_cooldown
from bot.security import parse_cb

logger = logging.getLogger("bat.messaging")
router = Router(name="messaging")

USERNAME_RE = re.compile(r"^@?[A-Za-z0-9_]{3,32}$")
ALBUM_WAIT = 1.0
_albums: dict[tuple[int, str], list[Message]] = {}


# ───────────── دکمه‌های کارت ─────────────
@router.callback_query(F.data.startswith("m:r:"))
async def cb_reply(callback: CallbackQuery) -> None:
    nums = parse_cb(callback.data, "m:r")
    uid = callback.from_user.id
    if nums is None or cb_too_fast(uid):
        await callback.answer()
        return
    async with get_session() as s:
        conv = await crud.get_member_conv(s, uid, nums[0])
        if conv is None:
            await callback.answer()
            return
        await crud.set_active(s, uid, conv.id, routing.ttl_for(conv, uid))
    # پیام جدیدی ساخته نمی‌شه و کارت هم دست‌نخورده می‌مونه؛ فقط toast
    await callback.answer(texts.REPLY_MODE_TOAST)


@router.callback_query(F.data.startswith("m:b:"))
async def cb_block(callback: CallbackQuery) -> None:
    nums = parse_cb(callback.data, "m:b")
    uid = callback.from_user.id
    if nums is None or cb_too_fast(uid):
        await callback.answer()
        return
    async with get_session() as s:
        conv = await crud.get_member_conv(s, uid, nums[0])
        if conv is None:
            await callback.answer()
            return
        other = conv.stranger_id if uid == conv.owner_id else conv.owner_id
        created = await crud.add_block(s, uid, other, conv.anon_code)
        me = await crud.get_user(s, uid)
        if me and me.active_conversation_id == conv.id:
            me.active_conversation_id = None
            me.active_until = None
    await callback.answer(texts.BLOCK_SUCCESS if created else texts.BLOCK_ALREADY, show_alert=True)


@router.callback_query(F.data.startswith("m:s:"))
async def cb_seen(callback: CallbackQuery) -> None:
    nums = parse_cb(callback.data, "m:s")
    if nums is None or cb_too_fast(callback.from_user.id):
        await callback.answer()
        return
    ok = await delivery.mark_seen(callback.bot, callback.from_user.id, nums[0])
    await callback.answer(texts.SEEN_TOAST if ok else None)


@router.message(Command("block"))
async def cmd_block(message: Message) -> None:
    uid = message.from_user.id
    reply = message.reply_to_message
    done = False
    if reply is not None:
        async with get_session() as s:
            ref = await crud.find_ref(s, uid, reply.message_id)
            conv = await crud.get_member_conv(s, uid, ref.conversation_id) if ref else None
            if conv is not None:
                other = conv.stranger_id if uid == conv.owner_id else conv.owner_id
                await crud.add_block(s, uid, other, conv.anon_code)
                done = True
    try:
        await message.delete()
    except TelegramAPIError:
        pass
    m = await message.answer(texts.BLOCK_SUCCESS if done else texts.NO_TARGET_HINT)
    delivery.schedule_delete(message.bot, m.chat.id, m.message_id, 6)


# ───────────── ویرایش پیام ─────────────
@router.edited_message()
async def on_edited(message: Message, bot: Bot) -> None:
    await delivery.sync_edit(bot, message)


# ───────────── ارسال بدون لینک ─────────────
@router.message(F.text == texts.BTN_SEND_NO_LINK)
async def start_no_link(message: Message) -> None:
    async with get_session() as s:
        user = await crud.upsert_user(s, message.from_user)
        user.pending_action = "await_username"
    await message.answer(texts.PROMPT_TARGET_USERNAME, reply_markup=keyboards.flow_cancel_keyboard())


async def _resolve_username(message: Message, user, text: str) -> bool:
    """True یعنی پیام مصرف شد."""
    reply = None
    async with get_session() as s:
        me = await crud.get_user(s, user.id)
        if not USERNAME_RE.match(text.strip()):
            reply = texts.TARGET_NOT_FOUND
        else:
            target = await crud.get_user_by_username(s, text)
            if target is None:
                reply = texts.TARGET_NOT_FOUND
            elif target.id == me.id:
                reply = texts.TARGET_IS_SELF
            elif not target.link_active:
                me.pending_action = None
                reply = texts.LINK_INACTIVE_FOR_VISITOR
            elif await crud.is_blocked(s, target.id, me.id):
                me.pending_action = None
                reply = texts.BLOCKED_CANT_SEND
            else:
                conv = await crud.get_or_create_conversation(s, target.id, me.id)
                await crud.set_active(s, me.id, conv.id, routing.VISITOR_TTL)
                me.pending_action = None
                reply = texts.PROMPT_TYPE_MESSAGE
    await message.answer(reply)
    return True


# ───────────── هندلر عمومی پیام‌ها (باید آخر ثبت بشه) ─────────────
async def _warn(bot: Bot, chat_id: int, text: str) -> None:
    """هشدارها خودشون rate limit دارن و بعد چند ثانیه پاک می‌شن (جزو گفتگو نیستن)."""
    if warn_cooldown.remaining(("w", chat_id), 6.0) > 0:
        return
    warn_cooldown.hit(("w", chat_id))
    try:
        m = await bot.send_message(chat_id, text)
        delivery.schedule_delete(bot, chat_id, m.message_id, 8)
    except TelegramAPIError:
        pass


async def _check_limits(session, conv, uid: int) -> str | None:
    if settings.max_unanswered and uid == conv.stranger_id:
        if await crud.count_unanswered(session, conv.id, uid) >= settings.max_unanswered:
            return texts.TOO_MANY_UNANSWERED
    if settings.daily_limit:
        since = utcnow() - datetime.timedelta(hours=24)
        if await crud.count_sent_since(session, conv.id, uid, since) >= settings.daily_limit:
            return texts.DAILY_LIMIT_HIT
    return None


_STATUS_TEXT = {
    Status.BLOCKED_BY_PEER: texts.BLOCKED_CANT_SEND,
    Status.YOU_BLOCKED: texts.YOU_BLOCKED_HINT,
    Status.BOT_BLOCKED: texts.FAIL_BOT_BLOCKED,
    Status.VOICE_FORBIDDEN: texts.FAIL_VOICE,
    Status.UNSUPPORTED: texts.UNSUPPORTED_KIND,
    Status.FORBIDDEN: texts.NO_TARGET_HINT,
    Status.FAILED: texts.FAIL_GENERIC,
}


async def _process(bot: Bot, msgs: list[Message], conv_id: int, uid: int, via: str) -> None:
    outcome = await delivery.deliver(bot, msgs, conv_id, uid)
    if outcome.status is Status.OK:
        if via == "active":  # مقصد فعال با هر پیام تمدید می‌شه
            async with get_session() as s:
                conv = await crud.get_member_conv(s, uid, conv_id)
                if conv is not None:
                    await crud.set_active(s, uid, conv_id, routing.ttl_for(conv, uid))
        return
    await _warn(bot, msgs[0].chat.id, _STATUS_TEXT.get(outcome.status, texts.FAIL_GENERIC))


async def _flush_album(bot: Bot, key: tuple[int, str], conv_id: int, uid: int, via: str) -> None:
    await asyncio.sleep(ALBUM_WAIT)
    msgs = sorted(_albums.pop(key, []), key=lambda m: m.message_id)
    if msgs:
        try:
            await _process(bot, msgs, conv_id, uid, via)
        except Exception:  # noqa: BLE001
            logger.exception("خطا در ارسال آلبوم")


@router.message()
async def on_message(message: Message, bot: Bot) -> None:
    if message.from_user is None:
        return
    uid = message.from_user.id
    text = message.text

    # بقیه‌ی اعضای یک آلبوم که بافرش باز شده
    if message.media_group_id:
        key = (uid, message.media_group_id)
        if key in _albums:
            _albums[key].append(message)
            return

    if text and text.startswith("/"):
        await message.answer(texts.UNKNOWN_COMMAND)
        return

    warn_text: str | None = None
    conv = None
    via = "none"
    async with get_session() as s:
        user = await crud.upsert_user(s, message.from_user)
        if user.pending_action == "await_username" and text:
            pending = True
        else:
            pending = False
            reply_id = message.reply_to_message.message_id if message.reply_to_message else None
            route = await routing.resolve(s, user, reply_id)
            conv, via = route.conv, route.via
            if conv is not None:
                warn_text = await _check_limits(s, conv, uid)
    if pending:
        await _resolve_username(message, user, text)
        return

    if conv is None:
        await _warn(bot, message.chat.id, texts.NO_TARGET_HINT)
        return
    if warn_text:
        await _warn(bot, message.chat.id, warn_text)
        return

    if message_cooldown.remaining(uid, settings.message_cooldown) > 0:
        await _warn(bot, message.chat.id, texts.TOO_FAST)
        return
    message_cooldown.hit(uid)  # آلبوم یک پیام حساب می‌شه

    if message.media_group_id:
        key = (uid, message.media_group_id)
        _albums[key] = [message]
        task = asyncio.create_task(_flush_album(bot, key, conv.id, uid, via))
        delivery._bg_tasks.add(task)
        task.add_done_callback(delivery._bg_tasks.discard)
        return

    await _process(bot, [message], conv.id, uid, via)
