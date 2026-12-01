from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from bot.handlers import all_routers


def build_bot(token: str) -> Bot:
    # بدون parse_mode: متن‌ها ساده‌ن و قالب‌بندی فقط با entities انجام می‌شه
    return Bot(token=token, default=DefaultBotProperties(link_preview_is_disabled=True))


def build_dispatcher() -> Dispatcher:
    # وضعیت‌ها در دیتابیس هستن؛ FSM استفاده نمی‌شه
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.filter(F.chat.type == "private")
    dp.edited_message.filter(F.chat.type == "private")
    dp.callback_query.filter(F.message.chat.type == "private")
    for r in all_routers():
        dp.include_router(r)
    return dp


async def set_public_commands(bot: Bot) -> None:
    # عمداً فقط دستورات عمومی؛ /unlock ‏/lock ‏/who اینجا معرفی نمی‌شن
    await bot.set_my_commands([BotCommand(command="start", description="شروع"),
                               BotCommand(command="help", description="راهنما")])
