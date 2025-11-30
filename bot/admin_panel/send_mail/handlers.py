from aiogram import Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message

from bot.admin_panel.send_mail.source import send_email
from bot.database.crud.dialogue_crud import DialogueCRUD
from bot.database.crud.files_crud import FileCRUD
from bot.database.database import SessionLocal
from bot.settings import Env
from bot.utils import is_admin


class ShortcutsSG(StatesGroup):
    title = State()
    topic = State()
    s_id = State()


def register_handlers(dp: Dispatcher):
    dp.message.register(cmd_send_file, CommandStart(deep_link=True), F.text.startswith("/start get_file_"))
    dp.message.register(cmd_send_report, F.text.startswith("/r"))


async def cmd_send_report(msg: Message):
    if not await is_admin(msg.from_user.id):
        await msg.answer("Недостаточно прав для формирования отчета.")
        return

    parts = msg.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].isdigit():
        await msg.answer("Формат: /r <ID диалога>")
        return

    dialogue_id = int(parts[1])

    async with SessionLocal() as session:
        dialogue = await DialogueCRUD.get_all_dialogue_d_id(session, dialogue_id)

    if dialogue is None:
        await msg.answer("Диалог не найден.")
        return

    subject, body = f"Диалог {Env.BOT_NAME} {dialogue.title}", dialogue.history or "История диалога отсутствует"
    if send_email(subject, body):
        await msg.answer(f"✅ Отчет отправлен ({subject})")
    else:
        await msg.answer("Ошибка, отчет не отправлен")


async def cmd_send_file(msg: Message):
    if not await is_admin(msg.from_user.id):
        await msg.answer("Файл не найден")
        return
    file_db_id = int(msg.text.split("_")[-1])
    async with SessionLocal() as session:
        file_response = await FileCRUD.get_file_by_id(session, file_db_id)
        if not file_response:
            await msg.reply("Файл не найден в базе данных.")
            return

        file_type = file_response.file_type
        file_id = file_response.file_id
        if file_type == 'photo':
            await msg.reply_photo(photo=file_id)
        elif file_type == 'video':
            await msg.reply_video(video=file_id)
        elif file_type == 'audio':
            await msg.reply_audio(audio=file_id)
        elif file_type == 'voice':
            await msg.reply_voice(voice=file_id)
        elif file_type == 'document':
            await msg.reply_document(document=file_id)
        elif file_type == 'video_note':
            await msg.reply_video_note(video_note=file_id)
        elif file_type == 'sticker':
            await msg.reply_sticker(sticker=file_id)
        elif file_type == 'animation':
            await msg.reply_animation(animation=file_id)
        else:
            await msg.reply("Тип файла не поддерживается для отправки.")
    # async with SessionLocal() as session:
    #     dialogue = await DialogueCRUD.get_active_dialogue_thread_id(session, msg.message_thread_id)
    # subject, body = f"Диалог {Env.BOT_NAME} {dialogue.title}", dialogue.history
    # if send_email(subject, body):
    #     await msg.answer(f"✅ Отчет отправлен ({subject})")
    # else:
    #     await msg.answer(f"Ошибка, отчет не отправлен")
