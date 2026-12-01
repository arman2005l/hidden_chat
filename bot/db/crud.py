"""همه‌ی کوئری‌ها. هیچ تابعی commit نمی‌کنه؛ get_session این کار رو می‌کنه."""
import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from bot.anon_code import generate_code
from bot.db.models import (
    Block,
    CardState,
    Conversation,
    Message,
    MessageRef,
    User,
    utcnow,
)

ANCHOR_ROLES = ("card", "own")


# ───────────── کاربران ─────────────
async def get_user(session, user_id: int) -> User | None:
    return await session.get(User, user_id)


async def get_user_by_link_code(session, code: str) -> User | None:
    return (await session.execute(select(User).where(User.link_code == code))).scalars().first()


async def get_user_by_username(session, username: str) -> User | None:
    uname = username.strip().lstrip("@").lower()
    if not uname:
        return None
    return (
        await session.execute(select(User).where(func.lower(User.username) == uname))
    ).scalars().first()


async def upsert_user(session, tg_user) -> User:
    """کاربر رو می‌سازه یا اسمش رو به‌روز می‌کنه. برای کم‌شدن نوشتن‌ها فقط در صورت تغییر می‌نویسه."""
    now = utcnow()
    user = await session.get(User, tg_user.id)
    first = (tg_user.first_name or "")[:128]
    uname = tg_user.username
    if user is None:
        user = User(id=tg_user.id, first_name=first, username=uname)
        session.add(user)
        await session.flush()
        return user
    if user.first_name != first:
        user.first_name = first
    if user.username != uname:
        user.username = uname
    if user.bot_blocked:
        user.bot_blocked = False
    if (now - user.last_seen) > datetime.timedelta(minutes=5):
        user.last_seen = now
    return user


async def set_active(session, user_id: int, conv_id: int | None, ttl: datetime.timedelta | None):
    user = await session.get(User, user_id)
    if user is None:
        return
    if conv_id is None or ttl is None:
        user.active_conversation_id = None
        user.active_until = None
    else:
        user.active_conversation_id = conv_id
        user.active_until = utcnow() + ttl


async def set_pending(session, user_id: int, action: str | None):
    user = await session.get(User, user_id)
    if user is not None:
        user.pending_action = action


# ───────────── گفتگوها ─────────────
async def _new_anon_code(session, owner_id: int) -> str:
    for _ in range(30):
        code = generate_code(6)
        exists = (
            await session.execute(
                select(Conversation.id).where(
                    Conversation.owner_id == owner_id, Conversation.anon_code == code
                )
            )
        ).first()
        if not exists:
            return code
    return generate_code(8)


async def get_conversation(session, conv_id: int) -> Conversation | None:
    return await session.get(Conversation, conv_id)


async def get_member_conv(session, user_id: int, conv_id: int) -> Conversation | None:
    """گفتگو فقط وقتی برمی‌گرده که کاربر یکی از دو طرفش باشه (ضد IDOR)."""
    conv = await session.get(Conversation, conv_id)
    if conv is None or user_id not in (conv.owner_id, conv.stranger_id):
        return None
    return conv


async def get_or_create_conversation(session, owner_id: int, stranger_id: int) -> Conversation:
    conv = (
        await session.execute(
            select(Conversation).where(
                Conversation.owner_id == owner_id, Conversation.stranger_id == stranger_id
            )
        )
    ).scalars().first()
    if conv:
        return conv
    conv = Conversation(
        owner_id=owner_id,
        stranger_id=stranger_id,
        anon_code=await _new_anon_code(session, owner_id),
    )
    session.add(conv)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        conv = (
            await session.execute(
                select(Conversation).where(
                    Conversation.owner_id == owner_id, Conversation.stranger_id == stranger_id
                )
            )
        ).scalars().first()
        if conv is None:
            raise
    return conv


async def list_user_conversations(session, user_id: int) -> list[Conversation]:
    rows = await session.execute(
        select(Conversation)
        .where((Conversation.owner_id == user_id) | (Conversation.stranger_id == user_id))
        .order_by(Conversation.last_activity_at.desc())
    )
    return list(rows.scalars())


async def count_messages(session, conv_id: int) -> int:
    return (
        await session.execute(select(func.count(Message.id)).where(Message.conversation_id == conv_id))
    ).scalar_one()


async def count_user_messages(session, conv_id: int, sender_id: int) -> int:
    return (
        await session.execute(
            select(func.count(Message.id)).where(
                Message.conversation_id == conv_id, Message.sender_id == sender_id
            )
        )
    ).scalar_one()


async def first_message_time(session, conv_id: int):
    return (
        await session.execute(
            select(func.min(Message.created_at)).where(Message.conversation_id == conv_id)
        )
    ).scalar_one()


async def count_sent_since(session, conv_id: int, sender_id: int, since: datetime.datetime) -> int:
    return (
        await session.execute(
            select(func.count(Message.id)).where(
                Message.conversation_id == conv_id,
                Message.sender_id == sender_id,
                Message.created_at >= since,
            )
        )
    ).scalar_one()


async def count_unanswered(session, conv_id: int, sender_id: int) -> int:
    """تعداد پیام‌های sender از آخرین پیامِ طرف مقابل."""
    last_other = (
        await session.execute(
            select(func.max(Message.id)).where(
                Message.conversation_id == conv_id, Message.sender_id != sender_id
            )
        )
    ).scalar_one()
    q = select(func.count(Message.id)).where(
        Message.conversation_id == conv_id, Message.sender_id == sender_id
    )
    if last_other:
        q = q.where(Message.id > last_other)
    return (await session.execute(q)).scalar_one()


# ───────────── پیام‌ها و ارجاع‌ها ─────────────
async def add_message(session, conv_id: int, sender_id: int, kind: str, content: str | None):
    msg = Message(conversation_id=conv_id, sender_id=sender_id, kind=kind, content=content)
    session.add(msg)
    await session.flush()
    return msg


async def add_ref(session, *, message_id, conv_id, chat_id, tg_message_id, role) -> MessageRef:
    ref = MessageRef(
        message_id=message_id,
        conversation_id=conv_id,
        chat_id=chat_id,
        tg_message_id=tg_message_id,
        role=role,
    )
    session.add(ref)
    return ref


async def find_ref(session, chat_id: int, tg_message_id: int) -> MessageRef | None:
    return (
        await session.execute(
            select(MessageRef)
            .where(MessageRef.chat_id == chat_id, MessageRef.tg_message_id == tg_message_id)
            .order_by(MessageRef.id.desc())
        )
    ).scalars().first()


async def refs_for_message(session, message_id: int) -> list[MessageRef]:
    return list(
        (await session.execute(select(MessageRef).where(MessageRef.message_id == message_id))).scalars()
    )


async def refs_for_chat_conv(session, chat_id: int, conv_id: int) -> list[MessageRef]:
    return list(
        (
            await session.execute(
                select(MessageRef).where(
                    MessageRef.chat_id == chat_id, MessageRef.conversation_id == conv_id
                )
            )
        ).scalars()
    )


async def refs_for_conv(session, conv_id: int) -> list[MessageRef]:
    return list(
        (await session.execute(select(MessageRef).where(MessageRef.conversation_id == conv_id))).scalars()
    )


async def last_anchor(session, chat_id: int, conv_id: int) -> int | None:
    """آخرین پیام «واقعی» گفتگو در این چت (کارت یا پیام خودِ کاربر). تأییدیه‌ها هیچ‌وقت ثبت نمی‌شن."""
    return (
        await session.execute(
            select(MessageRef.tg_message_id)
            .where(
                MessageRef.chat_id == chat_id,
                MessageRef.conversation_id == conv_id,
                MessageRef.role.in_(ANCHOR_ROLES),
            )
            .order_by(MessageRef.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def delete_refs(session, ref_ids: list[int]) -> None:
    if ref_ids:
        await session.execute(delete(MessageRef).where(MessageRef.id.in_(ref_ids)))


async def last_message_from_other(session, conv_id: int, user_id: int) -> Message | None:
    return (
        await session.execute(
            select(Message)
            .where(Message.conversation_id == conv_id, Message.sender_id != user_id)
            .order_by(Message.id.desc())
            .limit(1)
        )
    ).scalars().first()


# ───────────── وضعیت کارت‌ها ─────────────
async def get_card_state(session, chat_id: int, conv_id: int) -> int | None:
    row = await session.get(CardState, (chat_id, conv_id))
    return row.tg_message_id if row else None


async def set_card_state(session, chat_id: int, conv_id: int, tg_message_id: int | None):
    row = await session.get(CardState, (chat_id, conv_id))
    if tg_message_id is None:
        if row:
            await session.delete(row)
        return
    if row:
        row.tg_message_id = tg_message_id
    else:
        session.add(CardState(chat_id=chat_id, conversation_id=conv_id, tg_message_id=tg_message_id))


# ───────────── بلاک ─────────────
async def is_blocked(session, blocker_id: int, blocked_id: int) -> bool:
    return (
        await session.execute(
            select(Block.id).where(Block.blocker_id == blocker_id, Block.blocked_id == blocked_id)
        )
    ).first() is not None


async def add_block(session, blocker_id: int, blocked_id: int, anon_code: str) -> bool:
    existing = (
        await session.execute(
            select(Block).where(Block.blocker_id == blocker_id, Block.blocked_id == blocked_id)
        )
    ).scalars().first()
    if existing:
        existing.last_anon_code = anon_code
        return False
    session.add(Block(blocker_id=blocker_id, blocked_id=blocked_id, last_anon_code=anon_code))
    return True


async def list_blocks(session, blocker_id: int) -> list[Block]:
    return list(
        (
            await session.execute(
                select(Block).where(Block.blocker_id == blocker_id).order_by(Block.id)
            )
        ).scalars()
    )


async def remove_block(session, blocker_id: int, block_id: int) -> bool:
    row = await session.get(Block, block_id)
    if row is None or row.blocker_id != blocker_id:
        return False
    await session.delete(row)
    return True


# ───────────── حذف ─────────────
async def delete_message_rows(session, message_id: int) -> None:
    await session.execute(delete(MessageRef).where(MessageRef.message_id == message_id))
    await session.execute(delete(Message).where(Message.id == message_id))


async def clear_chat_state(session, chat_id: int, conv_id: int) -> None:
    await session.execute(
        delete(MessageRef).where(MessageRef.chat_id == chat_id, MessageRef.conversation_id == conv_id)
    )
    await session.execute(
        delete(CardState).where(CardState.chat_id == chat_id, CardState.conversation_id == conv_id)
    )


async def wipe_conversation(session, conv_id: int) -> None:
    await session.execute(delete(MessageRef).where(MessageRef.conversation_id == conv_id))
    await session.execute(delete(CardState).where(CardState.conversation_id == conv_id))
    await session.execute(delete(Message).where(Message.conversation_id == conv_id))
    await session.execute(
        update(User).where(User.active_conversation_id == conv_id).values(
            active_conversation_id=None, active_until=None
        )
    )
    await session.execute(delete(Conversation).where(Conversation.id == conv_id))


async def purge_older_than(session, cutoff: datetime.datetime) -> tuple[int, int]:
    r1 = await session.execute(delete(MessageRef).where(MessageRef.created_at < cutoff))
    r2 = await session.execute(delete(Message).where(Message.created_at < cutoff))
    return r1.rowcount or 0, r2.rowcount or 0
