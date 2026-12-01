"""بررسی دسترسی، پارس امن callback و منطق قفل‌شدنِ /unlock."""
import datetime
import hmac
from enum import Enum

from bot.db.models import utcnow

MAX_UNLOCK_FAILS = 5
LOCK_MINUTES = 15


class UnlockResult(Enum):
    OK = "ok"
    ALREADY = "already"
    WRONG = "wrong"
    LOCKED = "locked"


def parse_cb(data: str | None, prefix: str, nargs: int = 1) -> tuple[int, ...] | None:
    """
    callback_data رو امن پارس می‌کنه: «prefix:عدد[:عدد…]». هر چیز غیرعادی ← None.
    callback_data قابل‌جعله و هیچ‌وقت نباید اعتماد بشه.
    """
    if not data or len(data) > 64:
        return None
    parts = data.split(":")
    head = prefix.split(":")
    if len(parts) != len(head) + nargs or parts[: len(head)] != head:
        return None
    raw = parts[len(head):]
    # فقط رقم ASCII؛ int() خودش فاصله و خط‌جدید رو هم می‌پذیره، پس جداگانه چک می‌کنیم
    if not all(p.isascii() and p.isdigit() for p in raw):
        return None
    nums = tuple(int(p) for p in raw)
    if any(n < 0 or n > 2**62 for n in nums):
        return None
    return nums


def keys_equal(provided: str, real: str) -> bool:
    return hmac.compare_digest(provided.encode("utf-8"), real.encode("utf-8"))


async def try_unlock(session, user, provided: str, real_key: str, now: datetime.datetime | None = None) -> UnlockResult:
    """
    ۵ تلاش اشتباه ← قفل ۱۵ دقیقه‌ای. شمارنده و زمان قفل روی خودِ کاربر در دیتابیس
    ذخیره می‌شن (با ری‌استارت ریست نمی‌شن). هیچ لاگی از فعال‌سازی نوشته نمی‌شه.
    """
    now = now or utcnow()
    if user.unlock_locked_until and user.unlock_locked_until > now:
        return UnlockResult.LOCKED
    if user.unlock_locked_until:
        user.unlock_locked_until = None
        user.unlock_fail_count = 0

    ok = bool(real_key) and keys_equal(provided.strip(), real_key)
    if ok:
        user.unlock_fail_count = 0
        if user.is_special:
            return UnlockResult.ALREADY
        user.is_special = True
        return UnlockResult.OK

    user.unlock_fail_count = (user.unlock_fail_count or 0) + 1
    if user.unlock_fail_count >= MAX_UNLOCK_FAILS:
        user.unlock_locked_until = now + datetime.timedelta(minutes=LOCK_MINUTES)
        user.unlock_fail_count = 0
    return UnlockResult.WRONG
