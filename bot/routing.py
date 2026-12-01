"""تعیین گفتگوی مقصدِ یک پیام. ترتیب: ریپلای بومی ← مقصد فعال ← هیچ‌کدوم."""
import datetime
from dataclasses import dataclass

from bot.db import crud
from bot.db.models import Conversation, User, utcnow

REPLY_TTL = datetime.timedelta(minutes=30)     # بعد از زدن «پاسخ»
VISITOR_TTL = datetime.timedelta(hours=6)      # فرستنده‌ای که لینک رو باز کرده


@dataclass
class Route:
    conv: Conversation | None
    via: str  # reply | active | none


def ttl_for(conv: Conversation, user_id: int) -> datetime.timedelta:
    return REPLY_TTL if user_id == conv.owner_id else VISITOR_TTL


async def resolve(session, user: User, reply_to_message_id: int | None) -> Route:
    if reply_to_message_id:
        ref = await crud.find_ref(session, user.id, reply_to_message_id)
        if ref is not None:
            conv = await crud.get_member_conv(session, user.id, ref.conversation_id)
            if conv is not None:
                return Route(conv, "reply")
    if user.active_conversation_id and user.active_until and user.active_until > utcnow():
        conv = await crud.get_member_conv(session, user.id, user.active_conversation_id)
        if conv is not None:
            return Route(conv, "active")
    return Route(None, "none")
