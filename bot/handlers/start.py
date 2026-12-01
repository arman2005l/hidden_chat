from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import Message

from bot import keyboards, texts
from bot.db import crud
from bot.db.session import get_session
from bot.routing import VISITOR_TTL

router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    payload = (command.args or "").strip()[:32]
    reply: str | None = None
    greet_name: str | None = None
    show_welcome = not payload

    async with get_session() as s:
        visitor = await crud.upsert_user(s, message.from_user)
        visitor.pending_action = None
        if payload:
            owner = await crud.get_user_by_link_code(s, payload)
            if owner is None:
                reply = texts.INVALID_LINK
            elif owner.id == visitor.id:
                reply = texts.MAIN_MENU_HINT
            elif not owner.link_active:
                reply = texts.LINK_INACTIVE_FOR_VISITOR
            elif await crud.is_blocked(s, owner.id, visitor.id):
                reply = texts.BLOCKED_CANT_SEND
            else:
                conv = await crud.get_or_create_conversation(s, owner.id, visitor.id)
                await crud.set_active(s, visitor.id, conv.id, VISITOR_TTL)
                greet_name = owner.first_name or ""

    if show_welcome:
        await message.answer(texts.WELCOME)
        await message.answer(texts.MAIN_MENU_HINT, reply_markup=keyboards.main_menu_keyboard())
    elif greet_name is not None:
        await message.answer(texts.link_greeting(greet_name), reply_markup=keyboards.flow_cancel_keyboard())
    else:
        await message.answer(reply or texts.MAIN_MENU_HINT, reply_markup=keyboards.main_menu_keyboard())
