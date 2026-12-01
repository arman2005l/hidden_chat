"""ربات ساختگی: همه‌ی درخواست‌های تلگرام ثبت می‌شن و پاسخ مناسب برمی‌گرده (بدون شبکه)."""
import datetime
import itertools

import pytest
import pytest_asyncio
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery, CopyMessage, DeleteMessage, DeleteMessages, EditMessageCaption,
    EditMessageReplyMarkup, EditMessageText, SendMediaGroup, SendMessage, SetMessageReaction,
    TelegramMethod,
)
from aiogram.types import Chat, Message, MessageId, Update, User as TgUser

from bot import delivery, ratelimit
from bot.app import build_dispatcher
from bot.config import settings
from bot.db import session as dbs

BOT_ID = 4242
_DP = None  # روترها سراسری‌ان؛ Dispatcher فقط یک‌بار ساخته می‌شه


def get_dp():
    global _DP
    if _DP is None:
        _DP = build_dispatcher()
    return _DP


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls: list[TelegramMethod] = []
        self.counter = itertools.count(1000)
        self.fail_next: dict[str, Exception] = {}

    async def close(self): ...
    async def stream_content(self, *a, **k): yield b""

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        name = type(method).__name__
        if name in self.fail_next:
            raise self.fail_next.pop(name)
        if isinstance(method, (SendMessage,)):
            return Message(message_id=next(self.counter), date=datetime.datetime.now(),
                           chat=Chat(id=method.chat_id, type="private"), text=method.text)
        if isinstance(method, CopyMessage):
            return MessageId(message_id=next(self.counter))
        if isinstance(method, SendMediaGroup):
            return [Message(message_id=next(self.counter), date=datetime.datetime.now(),
                            chat=Chat(id=method.chat_id, type="private")) for _ in method.media]
        return True

    def of(self, cls, chat_id=None):
        out = [c for c in self.calls if isinstance(c, cls)]
        if chat_id is not None:
            out = [c for c in out if getattr(c, "chat_id", None) == chat_id]
        return out


class Harness:
    def __init__(self, bot, dp, fs):
        self.bot, self.dp, self.fs = bot, dp, fs
        self._uid = itertools.count(1)
        self._mid = itertools.count(1)
        self.users: dict[int, TgUser] = {}

    def user(self, uid, name, username=None):
        self.users[uid] = TgUser(id=uid, is_bot=False, first_name=name, username=username)
        return uid

    def _msg(self, uid, **kw):
        return Message(message_id=next(self._mid), date=datetime.datetime.now(),
                       chat=Chat(id=uid, type="private"), from_user=self.users[uid], **kw)

    async def send(self, uid, text=None, reply_to=None, **kw):
        m = self._msg(uid, text=text, **kw)
        if reply_to is not None:
            m = m.model_copy(update={"reply_to_message": Message(
                message_id=reply_to, date=datetime.datetime.now(), chat=Chat(id=uid, type="private"))})
        await self.dp.feed_update(self.bot, Update(update_id=next(self._uid), message=m))
        return m

    async def press(self, uid, data, on_message_id):
        from aiogram.types import CallbackQuery
        ratelimit.callback_cooldown._last.clear()  # ضد اسپم دکمه‌ها در تست مزاحم نشه
        cb = CallbackQuery(id=str(next(self._uid)), from_user=self.users[uid], chat_instance="x", data=data,
                           message=Message(message_id=on_message_id, date=datetime.datetime.now(),
                                           chat=Chat(id=uid, type="private")))
        await self.dp.feed_update(self.bot, Update(update_id=next(self._uid), callback_query=cb))

    async def edit(self, uid, message_id, text):
        m = Message(message_id=message_id, date=datetime.datetime.now(), chat=Chat(id=uid, type="private"),
                    from_user=self.users[uid], text=text, edit_date=1)
        await self.dp.feed_update(self.bot, Update(update_id=next(self._uid), edited_message=m))


@pytest_asyncio.fixture
async def h(tmp_path):
    dbs.init_engine(f"sqlite+aiosqlite:///{tmp_path}/t.db")
    await dbs.init_db()
    settings.message_cooldown = 0
    settings.special_access_key = "sesame"
    settings.bot_username = "bat_bot"
    settings.store_message_text = False
    settings.confirm_mode = "reaction"
    settings.max_unanswered = 0
    settings.daily_limit = 200
    for c in (ratelimit.message_cooldown, ratelimit.warn_cooldown, ratelimit.callback_cooldown, ratelimit.unlock_cooldown):
        c._last.clear()
    fs = FakeSession()
    bot = Bot("123456:TESTTOKEN", session=fs)
    delivery.schedule_delete = lambda *a, **k: None  # حذف‌های زمان‌دار در تست لازم نیست
    yield Harness(bot, get_dp(), fs)
    await dbs.dispose_db()
