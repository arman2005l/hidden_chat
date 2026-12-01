"""
تحویل پیام‌ها. قواعد ثابت:
- هیچ کارتی بعد از ارسال ادیت متنی نمی‌شه (جز همگام‌سازی ویرایشِ خودِ فرستنده).
- هیچ پیامی حذف نمی‌شه مگر با پاک‌کردن چت / ‎/del‎ / حذف کامل گفتگو.
- دکمه فقط روی آخرین کارت هر گفتگو می‌مونه.
- تأییدیه با reaction؛ هیچ‌وقت لنگر زنجیره ثبت نمی‌شه.
"""
import asyncio
import logging
from dataclasses import dataclass
from enum import Enum

from aiogram import Bot
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import (
    InputMediaAudio,
    InputMediaDocument,
    InputMediaPhoto,
    InputMediaVideo,
    LinkPreviewOptions,
    Message as TgMessage,
    ReactionTypeEmoji,
    ReplyParameters,
)

from bot import keyboards, texts
from bot.config import settings
from bot.db import crud
from bot.db.models import Conversation, Message, utcnow
from bot.db.session import get_session
from bot.render import (
    SAFE_MSG,
    caption_fits,
    header_anon,
    header_len,
    header_named,
    header_you,
    u16len,
    split_text,
    with_body,
)

logger = logging.getLogger("bat.delivery")

CAPTIONABLE = {"photo", "video", "voice", "audio", "document", "animation"}
HEADER_THEN_COPY = {"video_note", "sticker", "location", "contact", "dice", "poll", "venue"}
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)
REACT_DELIVERED = "👌"
REACT_SEEN = "👀"


class Status(Enum):
    OK = "ok"
    BLOCKED_BY_PEER = "blocked_by_peer"
    YOU_BLOCKED = "you_blocked"
    FORBIDDEN = "forbidden"
    UNSUPPORTED = "unsupported"
    BOT_BLOCKED = "bot_blocked"
    VOICE_FORBIDDEN = "voice_forbidden"
    FAILED = "failed"


@dataclass
class Outcome:
    status: Status
    message_db_id: int | None = None


_locks: dict[int, asyncio.Lock] = {}
_bg_tasks: set[asyncio.Task] = set()


def _lock_for(conv_id: int) -> asyncio.Lock:
    lock = _locks.get(conv_id)
    if lock is None:
        lock = _locks[conv_id] = asyncio.Lock()
    return lock


def cleanup_locks() -> int:
    idle = [k for k, v in _locks.items() if not v.locked()]
    for k in idle:
        del _locks[k]
    return len(idle)


def detect_kind(m: TgMessage) -> str | None:
    ct = getattr(m.content_type, "value", m.content_type)
    if ct == "text" or ct in CAPTIONABLE or ct in HEADER_THEN_COPY:
        return ct
    return None


async def _retry(fn):
    try:
        return await fn()
    except TelegramRetryAfter as e:
        await asyncio.sleep(min(float(e.retry_after), 30.0))
        return await fn()


def _reply(message_id: int | None) -> ReplyParameters | None:
    if not message_id:
        return None
    return ReplyParameters(message_id=message_id, allow_sending_without_reply=True)


def schedule_delete(bot: Bot, chat_id: int, message_id: int, delay: float = 5.0) -> None:
    async def _go():
        await asyncio.sleep(delay)
        try:
            await bot.delete_message(chat_id, message_id)
        except TelegramAPIError:
            pass

    task = asyncio.create_task(_go())
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)


async def delete_many(bot: Bot, chat_id: int, ids: list[int]) -> None:
    """حذف دسته‌ای؛ خطاها (پیام قدیمی/پاک‌شده) نادیده گرفته می‌شن."""
    ids = sorted(set(ids))
    for i in range(0, len(ids), 100):
        chunk = ids[i : i + 100]
        try:
            await bot.delete_messages(chat_id, chunk)
        except TelegramAPIError:
            for mid in chunk:
                try:
                    await bot.delete_message(chat_id, mid)
                except TelegramAPIError:
                    pass


async def strip_buttons(bot: Bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=None)
    except TelegramAPIError:
        pass


async def react(bot: Bot, chat_id: int, message_id: int, emoji: str) -> bool:
    try:
        await bot.set_message_reaction(
            chat_id=chat_id, message_id=message_id, reaction=[ReactionTypeEmoji(emoji=emoji)]
        )
        return True
    except TelegramAPIError:
        return False


async def confirm_delivery(bot: Bot, chat_id: int, message_id: int) -> None:
    """تأییدیه: reaction روی پیام خودِ کاربر. پیام جدید فقط در حالت fallback (و موقتی)."""
    if settings.confirm_mode != "message":
        if await react(bot, chat_id, message_id, REACT_DELIVERED):
            return
    try:
        m = await bot.send_message(chat_id, texts.DELIVERED_FALLBACK)
        schedule_delete(bot, chat_id, m.message_id)
    except TelegramAPIError:
        pass


def _header_for(conv: Conversation, sender, sender_id: int):
    if sender_id == conv.owner_id:
        return header_named(sender.first_name)
    return header_anon(conv.anon_code)


def _input_media(m: TgMessage, **cap):
    ct = getattr(m.content_type, "value", m.content_type)
    if ct == "photo":
        return InputMediaPhoto(media=m.photo[-1].file_id, **cap)
    if ct == "video":
        return InputMediaVideo(media=m.video.file_id, **cap)
    if ct == "document":
        return InputMediaDocument(media=m.document.file_id, **cap)
    if ct == "audio":
        return InputMediaAudio(media=m.audio.file_id, **cap)
    return None


async def deliver(bot: Bot, messages: list[TgMessage], conv_id: int, sender_id: int) -> Outcome:
    """messages: یک پیام، یا اعضای یک آلبوم (به ترتیب)."""
    first = messages[0]
    kind = "album" if len(messages) > 1 else detect_kind(first)
    if kind is None:
        return Outcome(Status.UNSUPPORTED)
    async with _lock_for(conv_id):
        return await _deliver_locked(bot, messages, kind, conv_id, sender_id)


async def _deliver_locked(bot, messages, kind, conv_id, sender_id) -> Outcome:
    first = messages[0]

    # ── ۱) خواندن (بدون هیچ نوشتنی، تا قفل SQLite موقع شبکه نگه‌داشته نشه) ──
    async with get_session() as s:
        conv = await crud.get_member_conv(s, sender_id, conv_id)
        sender = await crud.get_user(s, sender_id)
        if conv is None or sender is None:
            return Outcome(Status.FORBIDDEN)
        recipient_id = conv.stranger_id if sender_id == conv.owner_id else conv.owner_id
        recipient = await crud.get_user(s, recipient_id)
        if recipient is None:
            return Outcome(Status.FORBIDDEN)
        if await crud.is_blocked(s, recipient_id, sender_id):
            return Outcome(Status.BLOCKED_BY_PEER)
        if await crud.is_blocked(s, sender_id, recipient_id):
            return Outcome(Status.YOU_BLOCKED)
        header = _header_for(conv, sender, sender_id)
        anchor = await crud.last_anchor(s, recipient_id, conv_id)
        own_anchor = await crud.last_anchor(s, sender_id, conv_id)
        prev_card = await crud.get_card_state(s, recipient_id, conv_id)
        show_contact = recipient_id == conv.owner_id and bool(recipient.is_special)

    kb = keyboards.card_keyboard(conv_id, show_contact)
    protect = settings.protect_content
    sent: list[tuple[int, str]] = []
    holder: int | None = None
    stored_text: str | None = None

    # ── ۲) ارسال ──
    try:
        if kind == "text":
            body = first.text or ""
            stored_text = body
            chunks = split_text(body, SAFE_MSG - header_len(header) - 2) or [""]
            prev_id = anchor
            for i, chunk in enumerate(chunks):
                content = with_body(header if i == 0 else None, chunk)
                is_last = i == len(chunks) - 1
                m = await _retry(
                    lambda content=content, prev_id=prev_id, is_last=is_last: bot.send_message(
                        recipient_id,
                        **content.as_kwargs(),
                        reply_parameters=_reply(prev_id),
                        reply_markup=kb if is_last else None,
                        protect_content=protect,
                        link_preview_options=NO_PREVIEW,
                    )
                )
                sent.append((m.message_id, "card"))
                prev_id = m.message_id
            holder = sent[-1][0]

        elif kind == "album":
            cap_text = next((m.caption for m in messages if m.caption), "") or ""
            reply = _reply(anchor)
            inline_caption = caption_fits(header, cap_text)
            if inline_caption:
                cap = with_body(header, cap_text).as_kwargs(text_key="caption", entities_key="caption_entities")
            else:
                h = await _retry(
                    lambda: bot.send_message(
                        recipient_id, **with_body(header, None).as_kwargs(),
                        reply_parameters=reply, protect_content=protect, link_preview_options=NO_PREVIEW,
                    )
                )
                sent.append((h.message_id, "header"))
                reply = _reply(h.message_id)
                cap = {"caption": cap_text or None, "parse_mode": None}
            media = []
            for idx, m in enumerate(messages):
                im = _input_media(m, **(cap if idx == 0 else {"parse_mode": None}))
                if im is not None:
                    media.append(im)
            if not media:
                return Outcome(Status.UNSUPPORTED)
            res = await _retry(
                lambda: bot.send_media_group(recipient_id, media=media, reply_parameters=reply, protect_content=protect)
            )
            for idx, m in enumerate(res):
                sent.append((m.message_id, "card" if idx == 0 else "album_item"))
            holder = None  # تلگرام برای آلبوم دکمه نمی‌ده

        else:
            body = (first.caption or "") if kind in CAPTIONABLE else ""
            stored_text = body or None
            reply = _reply(anchor)
            if kind in CAPTIONABLE and caption_fits(header, body):
                content = with_body(header, body)
                m = await _retry(
                    lambda: bot.copy_message(
                        recipient_id, first.chat.id, first.message_id,
                        **content.as_kwargs(text_key="caption", entities_key="caption_entities"),
                        reply_parameters=reply, reply_markup=kb, protect_content=protect,
                    )
                )
            else:
                h = await _retry(
                    lambda: bot.send_message(
                        recipient_id, **with_body(header, None).as_kwargs(),
                        reply_parameters=reply, protect_content=protect, link_preview_options=NO_PREVIEW,
                    )
                )
                sent.append((h.message_id, "header"))
                reply2 = _reply(h.message_id)
                m = await _retry(
                    lambda: bot.copy_message(
                        recipient_id, first.chat.id, first.message_id,
                        reply_parameters=reply2, reply_markup=kb, protect_content=protect,
                    )
                )
            sent.append((m.message_id, "card"))
            holder = m.message_id

    except TelegramForbiddenError:
        await _cleanup_partial(bot, recipient_id, sent)
        async with get_session() as s:
            u = await crud.get_user(s, recipient_id)
            if u:
                u.bot_blocked = True
        return Outcome(Status.BOT_BLOCKED)
    except TelegramBadRequest as e:
        await _cleanup_partial(bot, recipient_id, sent)
        if "VOICE_MESSAGES_FORBIDDEN" in str(e).upper():
            return Outcome(Status.VOICE_FORBIDDEN)
        logger.warning("تحویل ناموفق (BadRequest): %s", type(e).__name__)
        return Outcome(Status.FAILED)
    except TelegramAPIError as e:
        await _cleanup_partial(bot, recipient_id, sent)
        logger.warning("تحویل ناموفق: %s", type(e).__name__)
        return Outcome(Status.FAILED)

    # ── ۳) برداشتن دکمه‌ی کارت قبلی ──
    if prev_card and prev_card != holder:
        await strip_buttons(bot, recipient_id, prev_card)

    # ── ۳.۵) زنجیره‌ی پیام‌های صاحب لینک در چت خودش ──
    own_ids = [m.message_id for m in messages]
    reposted = False
    if settings.thread_owner_replies and sender_id == conv.owner_id and kind != "album":
        new_id = await _repost_own(bot, first, kind, own_anchor)
        if new_id is not None:
            own_ids, reposted = [new_id], True

    # ── ۴) نوشتن در دیتابیس (کوتاه و یک‌جا) ──
    async with get_session() as s:
        rec = await crud.get_user(s, recipient_id)
        if rec is not None:
            rec.bot_blocked = False
            if rec.active_conversation_id not in (None, conv_id):
                # کارت از گفتگوی دیگه رسید؛ مقصد فعال ریست می‌شه تا پیام اشتباهی نره
                rec.active_conversation_id = None
                rec.active_until = None
        msg = await crud.add_message(
            s, conv_id, sender_id, kind, stored_text if settings.store_message_text else None
        )
        for tg_id, role in sent:
            await crud.add_ref(s, message_id=msg.id, conv_id=conv_id, chat_id=recipient_id,
                               tg_message_id=tg_id, role=role)
        for own_id in own_ids:
            await crud.add_ref(s, message_id=msg.id, conv_id=conv_id, chat_id=first.chat.id,
                               tg_message_id=own_id, role="own")
        await crud.set_card_state(s, recipient_id, conv_id, holder)
        c = await crud.get_conversation(s, conv_id)
        if c is not None:
            c.last_activity_at = utcnow()
        msg_id = msg.id

    # ── ۵) تأییدیه (برای پیام بازنشرشده لازم نیست؛ خودِ پیام نشونه‌ی تحویله) ──
    if not reposted:
        await confirm_delivery(bot, first.chat.id, first.message_id)
    return Outcome(Status.OK, msg_id)


async def _repost_own(bot: Bot, first: TgMessage, kind: str, own_anchor: int | None) -> int | None:
    """
    پیامِ صاحب لینک رو ربات در همون چت دوباره می‌فرسته، به‌صورت ریپلای:
    اگه خودش روی پیامی ریپلای زده همون، وگرنه آخرین پیام همین گفتگو. بعد نسخه‌ی تایپ‌شده پاک می‌شه.
    اگه هر مرحله‌ای شکست بخوره (یا پیام خیلی بلند باشه) None برمی‌گرده و پیام اصلی دست‌نخورده می‌مونه.
    """
    chat_id = first.chat.id
    target = first.reply_to_message.message_id if first.reply_to_message else own_anchor
    reply = _reply(target)
    header = header_you()
    try:
        if kind == "text":
            body = first.text or ""
            if u16len(body) + header_len(header) + 2 > SAFE_MSG:
                return None
            content = with_body(header, body)
            m = await _retry(
                lambda: bot.send_message(
                    chat_id, **content.as_kwargs(), reply_parameters=reply, link_preview_options=NO_PREVIEW
                )
            )
        elif kind in CAPTIONABLE:
            cap = first.caption or ""
            if not caption_fits(header, cap):
                return None
            content = with_body(header, cap)
            m = await _retry(
                lambda: bot.copy_message(
                    chat_id, chat_id, first.message_id,
                    **content.as_kwargs(text_key="caption", entities_key="caption_entities"),
                    reply_parameters=reply,
                )
            )
        else:
            m = await _retry(
                lambda: bot.copy_message(chat_id, chat_id, first.message_id, reply_parameters=reply)
            )
    except TelegramAPIError as e:
        logger.warning("بازنشر پیام صاحب لینک ناموفق: %s", type(e).__name__)
        return None
    try:
        await bot.delete_message(chat_id, first.message_id)
    except TelegramAPIError:
        pass
    return m.message_id


async def _cleanup_partial(bot, chat_id, sent):
    if sent:
        await delete_many(bot, chat_id, [i for i, _ in sent])


async def mark_seen(bot: Bot, user_id: int, conv_id: int) -> bool:
    """آخرین پیامِ طرف مقابل «دیده شد»؛ روی پیام اصلیِ فرستنده reaction 👀 می‌خوره (بدون پیام جدید)."""
    async with get_session() as s:
        conv = await crud.get_member_conv(s, user_id, conv_id)
        if conv is None:
            return False
        msg = await crud.last_message_from_other(s, conv_id, user_id)
        if msg is None:
            return False
        already = msg.seen
        msg.seen = True
        refs = await crud.refs_for_message(s, msg.id)
        own = sorted((r for r in refs if r.role == "own"), key=lambda r: r.id)
    if own and not already:
        await react(bot, own[0].chat_id, own[0].tg_message_id, REACT_SEEN)
    return True


async def sync_edit(bot: Bot, edited: TgMessage) -> None:
    """وقتی فرستنده پیام خودش رو ویرایش کرد، کارتِ گیرنده هم به‌روز بشه."""
    async with get_session() as s:
        ref = await crud.find_ref(s, edited.chat.id, edited.message_id)
        if ref is None or ref.role != "own" or ref.message_id is None:
            return
        msg = await s.get(Message, ref.message_id)
        conv = await s.get(Conversation, ref.conversation_id)
        if msg is None or conv is None:
            return
        refs = await crud.refs_for_message(s, msg.id)
        cards = [r for r in refs if r.role == "card"]
        if len(cards) != 1 or any(r.role == "header" for r in refs):
            return
        card = cards[0]
        sender = await crud.get_user(s, msg.sender_id)
        recipient = await crud.get_user(s, card.chat_id)
        if sender is None or recipient is None:
            return
        header = _header_for(conv, sender, msg.sender_id)
        holder = await crud.get_card_state(s, card.chat_id, conv.id)
        show_contact = recipient.id == conv.owner_id and bool(recipient.is_special)
        kind = msg.kind
    kb = keyboards.card_keyboard(conv.id, show_contact) if holder == card.tg_message_id else None
    try:
        if kind == "text" and edited.text is not None:
            content = with_body(header, edited.text)
            if header_len(header) + len(edited.text) < SAFE_MSG:
                await bot.edit_message_text(
                    chat_id=card.chat_id, message_id=card.tg_message_id,
                    **content.as_kwargs(), reply_markup=kb, link_preview_options=NO_PREVIEW,
                )
        elif kind in CAPTIONABLE:
            cap = edited.caption or ""
            if caption_fits(header, cap):
                content = with_body(header, cap)
                await bot.edit_message_caption(
                    chat_id=card.chat_id, message_id=card.tg_message_id,
                    **content.as_kwargs(text_key="caption", entities_key="caption_entities"),
                    reply_markup=kb,
                )
    except TelegramAPIError:
        pass
