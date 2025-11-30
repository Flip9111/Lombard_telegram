from aiogram import Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, InlineKeyboardButton, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.database.crud.dialogue_crud import DialogueCRUD
from bot.database.crud.shortcut_crud import ShortcutCRUD
from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.database.schemas import ShortcutCreate
from bot.settings import Env
from bot.utils import is_admin


class ShortcutsSG(StatesGroup):
    title = State()
    topic = State()
    s_id = State()


def register_handlers(dp: Dispatcher):
    dp.message.register(cmd_show_shortcuts, Command("w"))
    dp.message.register(cmd_new_shortcuts, Command("w_new"))
    dp.message.register(cmd_del_shortcuts, Command("w_del"))
    dp.callback_query.register(hnd_send_shortcuts, F.data.startswith("send_shortcuts_"))

    dp.message.register(shortcut_get_title, ShortcutsSG.title)
    dp.message.register(shortcut_get_topic, ShortcutsSG.topic)
    dp.message.register(shortcut_get_s_id, ShortcutsSG.s_id)


async def cmd_show_shortcuts(msg: Message):
    if not await is_admin(msg.from_user.id):
        await msg.answer("Недостаточно прав для использования этой команды.")
        return

    parts = msg.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].isdigit():
        await msg.answer("Формат: /w <ID диалога>")
        return

    dialogue_id = int(parts[1])

    async with SessionLocal() as session:
        dialog = await DialogueCRUD.get_all_dialogue_d_id(session, dialogue_id)

    if dialog is None:
        await msg.answer("Диалог не найден.")
        return

    text_msg = "Нажмите на номер чтобы прислать быстрый ответ:\n"
    builder = InlineKeyboardBuilder()

    async with SessionLocal() as session:
        shortcuts = await ShortcutCRUD.get_all_shortcuts(session)
        for shortcut in shortcuts:
            text_msg += f"<b>№{shortcut.s_id}</b> {shortcut.title} <blockquote expandable>{shortcut.topic}</blockquote>\n\n"

            builder.row(
                InlineKeyboardButton(
                    text=f"№{shortcut.s_id} {shortcut.title}",
                    callback_data=f"send_shortcuts_{shortcut.s_id}_{dialogue_id}"
                )
            )

    await msg.answer(text_msg, reply_markup=builder.as_markup())


async def hnd_send_shortcuts(call: CallbackQuery):
    if not await is_admin(call.from_user.id):
        await call.answer("Недостаточно прав", show_alert=True)
        return

    data = call.data[15:].split("_")
    shortcut_id = int(data[0])
    dialogue_id = int(data[1])

    async with SessionLocal() as session:
        shortcut = await ShortcutCRUD.get_shortcut_by_id(session, shortcut_id)
        dialogue = await DialogueCRUD.get_all_dialogue_d_id(session, dialogue_id)

        if shortcut is None or dialogue is None:
            await call.answer("Данные не найдены", show_alert=True)
            return

        user = await UserCRUD.get_user_by_id(session, dialogue.user_id)
        await DialogueCRUD.add_message_to_history(session, dialogue.d_id, call.message)

    await call.bot.send_message(user.t_id, shortcut.topic)
    await call.message.answer(f"Быстрый ответ {shortcut.title} был отправлен пользователю {user.t_id}")


async def cmd_new_shortcuts(msg: Message, state: FSMContext):
    await msg.answer("Пришли краткое имя для 'быстрого ответа':")
    await state.set_state(ShortcutsSG.title.state)


async def shortcut_get_title(msg: Message, state: FSMContext):
    await state.update_data(title=msg.text)
    await msg.answer("Пришли текст сообщения для 'быстрого ответа':")
    await state.set_state(ShortcutsSG.topic.state)


async def shortcut_get_topic(msg: Message, state: FSMContext):
    data = await state.get_data()
    async with SessionLocal() as session:
        shortcut_data = ShortcutCreate(
            title=data["title"],
            topic=msg.text
        )
        shortcut = await ShortcutCRUD.create_shortcut(session, shortcut_data)
    shortcut_title = data.get("title", "")
    await msg.answer(
        "Вы сделали 'быстрый ответ' №{num}\n\n{title}\n<code>{body}</code>".format(
            num=shortcut.s_id,
            title=shortcut_title,
            body=msg.text
        )
    )
    await state.clear()


async def cmd_del_shortcuts(msg: Message, state: FSMContext):
    await msg.answer("Пришли номер 'быстрого ответа' для его удаления (например 12)")
    await state.set_state(ShortcutsSG.s_id.state)


async def shortcut_get_s_id(msg: Message, state: FSMContext):
    await state.clear()
    if not msg.text.isdigit():
        await msg.answer("Не верный ввод")
        return

    async with SessionLocal() as session:
        shortcut = await ShortcutCRUD.get_shortcut_by_id(session, int(msg.text))
        if shortcut is None:
            await msg.answer(f"'Быстрый ответ' с таким номером не найден")
            return
        await ShortcutCRUD.delete_shortcut(session, shortcut.s_id)
        await msg.answer("Получилось, вы удалили 'быстрый ответ'")
