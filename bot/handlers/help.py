from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot import texts

router = Router(name="help")


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(texts.HELP)
