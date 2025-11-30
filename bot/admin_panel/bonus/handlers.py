from aiogram import Dispatcher, F, Bot
from aiogram.filters import CommandStart
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram_dialog import DialogManager, StartMode

from bot.admin_panel.bonus.dialog import BonusSG
from bot.database.crud.bonus_crud import BonusCRUD
from bot.database.crud.user_bonus_crud import UserBonusCRUD
from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.database.schemas import UserCreate, UserBonusCreate
from bot.init.handlers import get_main_btn
from bot.settings import CALL_CMD_BONUSES, Env


def register_handlers(dp: Dispatcher):
    dp.message.register(show_nemu,
                        F.text.startswith("/actions"))

    dp.message.register(show_all_bonus, F.text == CALL_CMD_BONUSES)
    dp.message.register(start_bonus_ref, CommandStart(deep_link=True), F.text.startswith("/start rs"))


async def show_nemu(msg: Message, bot: Bot, dialog_manager: DialogManager) -> None:
    await dialog_manager.start(BonusSG.main, mode=StartMode.RESET_STACK)


async def start_bonus_ref(msg: Message, bot: Bot) -> None:
    if await UserCRUD.get_user_by_tg_id(msg.from_user.id) is None:
        new_user = UserCreate(
            t_id=msg.from_user.id,
            username=msg.from_user.username,
            first_name=msg.from_user.first_name,
            last_name=msg.from_user.last_name,
        )
        async with SessionLocal() as db:
            await UserCRUD.create_user(db, new_user)
        await msg.answer("Добро пожаловать! Я бот ломбарда, готов помочь вам",
                         reply_markup=get_main_btn().as_markup(resize_keyboard=True))
    ref_data = msg.text.split()[-1]

    async with SessionLocal() as session:
        # Получение бонуса по реферальному коду
        bonus = await BonusCRUD.get_id_from_ref(session, ref_data)
        user_id = await UserCRUD.get_user_u_id_by_tg_id(session, msg.from_user.id)
        if bonus is None:
            await msg.answer("Неверный реферальный код или бонус не найден.")
            return
        if await UserBonusCRUD.has_bonus(session, user_id, bonus.b_id):
            await msg.answer("Вы уже получали этот бонус")
            return
        new_user_bonus_data = UserBonusCreate(
            user_id=user_id,
            bonus_id=bonus.b_id
        )
        new_user_bonus = await UserBonusCRUD.create_user_bonus(session, new_user_bonus_data)

    await msg.answer(f"Вы получили бонус {bonus.title} до {new_user_bonus.expiration_date.strftime('%d.%m.%Y')}",
                     reply_markup=get_main_btn().as_markup(resize_keyboard=True))


async def show_all_bonus(msg: Message) -> None:
    async with SessionLocal() as session:
        # Получаем ID пользователя асинхронно с `await`
        user_id = await UserCRUD.get_user_u_id_by_tg_id(session, msg.from_user.id)

        if user_id is None:
            await msg.answer("Пользователь не найден.")
            return

        # Получаем текст с активными бонусами пользователя через `run_sync`
        text = await session.run_sync(lambda db: UserBonusCRUD.get_active_bonuses_string_for_user(db, user_id))
        await msg.answer(text)
