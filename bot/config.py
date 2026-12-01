"""تنظیمات از .env خوانده می‌شه. هیچ مقدار خالی ربات رو کرش نمی‌کنه."""
import logging
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("bat.config")


def _s(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _i(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("مقدار %s عدد معتبر نیست؛ پیش‌فرض استفاده می‌شه", name)
        return default


def _b(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    bot_token: str = field(default_factory=lambda: _s("BOT_TOKEN"))
    bot_username: str = field(default_factory=lambda: _s("BOT_USERNAME").lstrip("@"))
    database_url: str = field(
        default_factory=lambda: _s("DATABASE_URL", "sqlite+aiosqlite:///data/bat.db")
    )
    special_access_key: str = field(default_factory=lambda: _s("SPECIAL_ACCESS_KEY"))
    owner_id: int = field(default_factory=lambda: _i("OWNER_ID", 0))
    message_cooldown: int = field(default_factory=lambda: _i("MESSAGE_COOLDOWN", 10))
    store_message_text: bool = field(default_factory=lambda: _b("STORE_MESSAGE_TEXT", False))
    protect_content: bool = field(default_factory=lambda: _b("PROTECT_CONTENT", True))
    confirm_mode: str = field(default_factory=lambda: _s("CONFIRM_MODE", "reaction").lower())
    retention_days: int = field(default_factory=lambda: _i("RETENTION_DAYS", 30))
    max_unanswered: int = field(default_factory=lambda: _i("MAX_UNANSWERED", 0))
    daily_limit: int = field(default_factory=lambda: _i("DAILY_LIMIT", 200))
    # پیام‌های صاحب لینک توسط ربات دوباره (به‌صورت ریپلای) در چت خودش ارسال می‌شن تا زنجیره کامل باشه
    thread_owner_replies: bool = field(default_factory=lambda: _b("THREAD_OWNER_REPLIES", True))


settings = Settings()
