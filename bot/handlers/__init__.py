from aiogram import Router


def all_routers() -> list[Router]:
    """ترتیب مهمه: هندلر عمومیِ پیام‌ها (messaging.on_message) باید آخر باشه."""
    from bot.handlers import (
        blocklist, common, errors, help as help_h, link, privacy, settings, special, start,
    )
    from bot.handlers import messaging

    # messaging شامل هندلر عمومیه؛ پس بعد از همه‌ی منوها و دستورها
    return [
        errors.router, start.router, special.router, privacy.router, blocklist.router,
        link.router, settings.router, help_h.router, common.router, messaging.router,
    ]
