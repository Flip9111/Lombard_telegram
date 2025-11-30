from aiogram import Dispatcher
from aiogram.filters import Command
from aiogram.types import Message

from bot.database.crud.dialogue_crud import DialogueCRUD
from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.utils import is_admin


def register_handlers(dp: Dispatcher):
    dp.message.register(cmd_ban, Command("ban"))
    dp.message.register(cmd_unban, Command("unban"))


async def cmd_ban(msg: Message):
    if not await is_admin(msg.from_user.id):
        await msg.answer("Недостаточно прав для выполнения команды.")
        return

    parts = msg.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].isdigit():
        await msg.answer("Формат: /ban <ID диалога>")
        return

    dialogue_id = int(parts[1])

    async with SessionLocal() as session:
        dialogue = await DialogueCRUD.get_all_dialogue_d_id(session, dialogue_id)
        if dialogue is None:
            await msg.answer("Диалог не найден.")
            return
        await UserCRUD.set_ban(session, dialogue.user_id)

    await msg.answer("Пользователь заблокирован.")


async def cmd_unban(msg: Message):
    if not await is_admin(msg.from_user.id):
        await msg.answer("Недостаточно прав для выполнения команды.")
        return

    parts = msg.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].isdigit():
        await msg.answer("Формат: /unban <ID диалога>")
        return

    dialogue_id = int(parts[1])

    async with SessionLocal() as session:
        dialogue = await DialogueCRUD.get_all_dialogue_d_id(session, dialogue_id)
        if dialogue is None:
            await msg.answer("Диалог не найден.")
            return
        await UserCRUD.set_ban(session, dialogue.user_id, False)

    await msg.answer("Пользователь разблокирован.")
