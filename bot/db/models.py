import datetime
import secrets

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA_VERSION = 2


def utcnow() -> datetime.datetime:
    """زمان UTC بدون tzinfo (برای سازگاری SQLite/Postgres)."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def _gen_link_code() -> str:
    return secrets.token_hex(5)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    first_name: Mapped[str] = mapped_column(String(128), default="")
    username: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    link_code: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, default=_gen_link_code
    )
    link_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_special: Mapped[bool] = mapped_column(Boolean, default=False)
    unlock_fail_count: Mapped[int] = mapped_column(Integer, default=0)
    unlock_locked_until: Mapped[datetime.datetime | None] = mapped_column(
        DateTime, nullable=True
    )
    # مقصد فعالِ پیام‌های ساده (بعد از «پاسخ» یا باز کردن لینک)
    active_conversation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active_until: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    # مرحله‌ی در انتظارِ ورودی (مثلاً یوزرنیم مقصد) — پایدار، نه در حافظه
    pending_action: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bot_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)


class Conversation(Base):
    """یک گفتگوی ناشناس بین صاحب لینک (owner) و فرستنده‌ی ناشناس (stranger)."""

    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("owner_id", "stranger_id", name="uq_conv_owner_stranger"),
        UniqueConstraint("owner_id", "anon_code", name="uq_conv_owner_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    stranger_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    anon_code: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)
    last_activity_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    sender_id: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(String(16))
    content: Mapped[str | None] = mapped_column(Text, nullable=True)  # فقط اگر STORE_MESSAGE_TEXT
    seen: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)


class MessageRef(Base):
    """
    نگاشت پیام‌های واقعی تلگرام به پیام منطقی. نقش‌ها:
    card (کارت دریافتی)، own (پیام خودِ کاربر)، header، album_item، reveal.
    فقط card و own «لنگر زنجیره» هستن.
    """

    __tablename__ = "message_refs"
    __table_args__ = (
        Index("ix_ref_chat_tg", "chat_id", "tg_message_id"),
        Index("ix_ref_chat_conv", "chat_id", "conversation_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"), nullable=True, index=True
    )
    conversation_id: Mapped[int] = mapped_column(Integer, index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    tg_message_id: Mapped[int] = mapped_column(BigInteger)
    role: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)


class CardState(Base):
    """آخرین کارتِ دکمه‌دار در هر چت و گفتگو (برای برداشتن دکمه‌ی کارت قبلی)."""

    __tablename__ = "card_state"

    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    conversation_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    tg_message_id: Mapped[int] = mapped_column(BigInteger)


class Block(Base):
    """بلاک یک‌طرفه: blocker جلوی ارسال blocked به خودش رو می‌گیره."""

    __tablename__ = "blocks"
    __table_args__ = (UniqueConstraint("blocker_id", "blocked_id", name="uq_block_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    blocker_id: Mapped[int] = mapped_column(BigInteger, index=True)
    blocked_id: Mapped[int] = mapped_column(BigInteger)
    last_anon_code: Mapped[str] = mapped_column(String(8), default="")
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=utcnow)


class SchemaVersion(Base):
    __tablename__ = "schema_version"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
