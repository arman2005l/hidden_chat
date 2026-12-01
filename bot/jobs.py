"""کارهای پس‌زمینه: پاک‌سازی rate limit، قفل‌ها، و حذف متادیتای قدیمی (RETENTION_DAYS)."""
import asyncio
import datetime
import logging

from bot import delivery, ratelimit
from bot.config import settings
from bot.db import crud
from bot.db.models import utcnow
from bot.db.session import get_session

logger = logging.getLogger("bat.jobs")


def cleanup_memory() -> None:
    for c in (ratelimit.message_cooldown, ratelimit.warn_cooldown,
              ratelimit.callback_cooldown, ratelimit.unlock_cooldown):
        c.cleanup(3600)
    delivery.cleanup_locks()


async def purge_old() -> tuple[int, int]:
    if settings.retention_days <= 0:
        return 0, 0
    cutoff = utcnow() - datetime.timedelta(days=settings.retention_days)
    async with get_session() as s:
        return await crud.purge_older_than(s, cutoff)


async def run_forever() -> None:
    while True:
        try:
            cleanup_memory()
            refs, msgs = await purge_old()
            if refs or msgs:
                logger.info("پاک‌سازی: %s ارجاع، %s پیام", refs, msgs)
        except Exception:  # noqa: BLE001
            logger.exception("خطا در jobs")
        await asyncio.sleep(3600)
