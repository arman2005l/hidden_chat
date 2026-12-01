import asyncio
import logging
import sys

from bot.app import build_bot, build_dispatcher, set_public_commands
from bot.config import settings
from bot.db.session import dispose_db, init_db
from bot.jobs import run_forever

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger("bat.run")


async def main() -> None:
    if not settings.bot_token:
        logger.error("BOT_TOKEN تنظیم نشده؛ .env رو پر کن.")
        return
    if not settings.bot_username:
        logger.warning("BOT_USERNAME خالیه؛ لینک‌های ناشناس درست ساخته نمی‌شن.")
    await init_db()
    bot = build_bot(settings.bot_token)
    dp = build_dispatcher()
    jobs = asyncio.create_task(run_forever())
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await set_public_commands(bot)
        logger.info("ربات خفاش استارت شد.")
        await dp.start_polling(bot, allowed_updates=["message", "edited_message", "callback_query"])
    finally:
        jobs.cancel()
        await bot.session.close()
        await dispose_db()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
