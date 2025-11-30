from aiogram import Dispatcher
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import KeyboardButton
from aiogram.types import Message
from aiogram.utils.keyboard import ReplyKeyboardBuilder

from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.database.schemas import UserCreate
from bot.settings import ALL_KEYBOARD


def register_handlers(dp: Dispatcher):
    dp.message.register(cmd_start, CommandStart())
    dp.message.register(cmd_cancel, Command("cancel"))
    dp.message.register(cmd_help, Command("help"))
    dp.message.register(cmd_start_evaluation, Command("start_evaluation"))
    dp.message.register(cmd_finish_evaluation, Command("finish_evaluation"))


async def cmd_cancel(msg: Message, state: FSMContext) -> None:
    await state.clear()
    await msg.answer("Отправка сообщений остановлена")


async def cmd_start(msg: Message, state: FSMContext) -> None:
    await state.clear()
    if await UserCRUD.get_user_by_tg_id(msg.from_user.id) is None:
        new_user = UserCreate(
            t_id=msg.from_user.id,
            username=msg.from_user.username,
            first_name=msg.from_user.first_name,
            last_name=msg.from_user.last_name,
        )
        async with SessionLocal() as db:
            await UserCRUD.create_user(db, new_user)
        await msg.answer("Добро пожаловать! Я бот ломбарда, готов помочь вам", reply_markup=get_main_btn().as_markup(resize_keyboard=True))
    else:
        await msg.answer("С возвращением! Чем могу помочь сегодня?", reply_markup=get_main_btn().as_markup(resize_keyboard=True))


async def cmd_help(msg: Message, state: FSMContext) -> None:
    """Команда помощи"""
    help_text = """
<b>📖 Справка по командам бота</b>

<b>Основные команды:</b>
/start - Запустить бота
/cancel - Отменить текущее действие
/help - Показать эту справку

<b>Оценка товаров:</b>
/start_evaluation - Начать новую оценку
/finish_evaluation - Завершить текущую оценку

<b>Как работать с ботом:</b>
1️⃣ Используйте кнопку "Начать оценку" или команду /start_evaluation
2️⃣ Дождитесь подключения оценщика
3️⃣ Общайтесь с оценщиком в чате
4️⃣ Завершите оценку командой /finish_evaluation

<b>Дополнительные возможности:</b>
• 📍 Найти ближайший офис
• ❓ Задать вопрос
• 💬 Просмотреть диалоги
• 🎁 Мои скидки / бонусы

По всем вопросам обращайтесь к администратору.
"""
    await msg.answer(help_text)


async def cmd_start_evaluation(msg: Message, state: FSMContext) -> None:
    """Команда начала оценки - перенаправляет на обработчик из evaluation_chat"""
    from bot.evaluation_chat.handlers import start_evaluation
    await start_evaluation(msg, state)


async def cmd_finish_evaluation(msg: Message, state: FSMContext) -> None:
    """Команда завершения оценки - перенаправляет на обработчик из evaluation_chat"""
    from bot.evaluation_chat.handlers import finish_evaluation
    await finish_evaluation(msg)


def get_main_btn():
    builder = ReplyKeyboardBuilder()
    for button_text in ALL_KEYBOARD:
        builder.row(KeyboardButton(text=button_text))
    return builder
