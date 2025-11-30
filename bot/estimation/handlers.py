import asyncio
from datetime import datetime, time

from aiogram import Dispatcher, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, InlineKeyboardButton, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger

from bot.database.crud.dialogue_crud import DialogueCRUD
from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.database.schemas import DialogueCreate
from bot.evaluation_chat.handlers import start_evaluation
from bot.settings import Env, TIMEZONE, CALL_CMD_ESTIMATE, ALL_KEYBOARD
from bot.utils import get_cache

cache = get_cache()


class EstimationSG(StatesGroup):
    MSG = State()


def register_handlers(dp: Dispatcher):
    dp.message.register(hnd_cmd_estimate, F.text == CALL_CMD_ESTIMATE)
    dp.message.register(send_estimate, EstimationSG.MSG)
    dp.callback_query.register(hnd_estimate, F.data.startswith("estimate_"))


async def hnd_cmd_estimate(msg: Message, state: FSMContext):
    await state.clear()

    user_role = None
    is_operator = False
    is_banned = False
    async with SessionLocal() as db:
        user = await UserCRUD.fetch_user_by_tg_id(db, msg.from_user.id)
        if user:
            user_role = user.role
            is_operator = user.role in {"operator", "admin"} or msg.from_user.id in Env.ADMIN_IDS
            is_banned = bool(user.in_ban)
        else:
            # Если пользователя нет в БД, но его ID в ADMIN_IDS, считаем его администратором
            is_operator = msg.from_user.id in Env.ADMIN_IDS
            if is_operator:
                user_role = "admin (from ADMIN_IDS)"
                logger.info(f"[ESTIMATION] Пользователь {msg.from_user.id} не найден в БД, но в ADMIN_IDS - считаем администратором")

    logger.info(
        "Получено обращение на оценку от %s: role=%s, is_operator=%s, is_banned=%s",
        msg.from_user.id,
        user_role,
        is_operator,
        is_banned,
    )
    logger.info(f"[ESTIMATION] Детали пользователя: tg_id={msg.from_user.id}, role={user_role}, is_operator={is_operator}, ADMIN_IDS={Env.ADMIN_IDS}")

    if is_operator:
        logger.info("Перенаправляем пользователя %s (role=%s) в модуль оценки", msg.from_user.id, user_role)
        await start_evaluation(msg, state)
        return

    if is_banned:
        await msg.answer("Ошибка")
        return

    builder = InlineKeyboardBuilder()
    builder.add(InlineKeyboardButton(
        text="Золото",
        callback_data=f"estimate_gold")
    )
    builder.add(InlineKeyboardButton(
        text="Технику",
        callback_data=f"estimate_tech")
    )
    await msg.answer("Что вы хотите оценить?", reply_markup=builder.as_markup())


async def hnd_estimate(call: CallbackQuery, state: FSMContext):
    await state.update_data(PRODUCT=call.data[9:])
    if call.data[9:] == "gold":
        await call.message.answer(
            "📝 Укажите какое украшение хотите оценить, сколько весит, какая проба\n🔴 Если есть повреждения, вставки камней - напишите\n🖼️Прикрепите фото (для более точной оценки)")
        await state.set_state(EstimationSG.MSG.state)
    elif call.data[9:] == "tech":
        await call.message.answer(
            "📝Укажите: название, модель, состояние и комплект техники\n🔴 Если есть дефекты, потертости, трещины - напишите\n🖼️Прикрепите фото (для более точной оценки)")
        await state.set_state(EstimationSG.MSG.state)


async def forwarding_msg(msg: Message, topic_name: str) -> None:
    d_id = await creating_topic(msg, msg.from_user.id, topic_name)
    if d_id is None:
        return

    async with SessionLocal() as session:
        await DialogueCRUD.set_active_dialogue(session, d_id)

    await msg.answer("Ваш запрос обрабатывается, оценка займёт 5 минут")
    # if not is_within_working_hours():
    #     await msg.answer(
    #         "В данный момент специалисты отдыхают, но ответят на вашу заявку сразу же, как только вернутся на работу.", )


async def creating_topic(msg: Message, user_tg_id: int, topic_name):
    title = creating_title_topic(msg)

    async with SessionLocal() as session:
        current_permission = cache.get(f"user:{user_tg_id}:permissions")
        data = current_permission is not None and current_permission.decode() == "create_chats"
        if not data:
            cache.delete(f"user:{user_tg_id}:permissions")
            if (await UserCRUD.recently_created_dialog(session, user_tg_id)):
                dialogue = (await DialogueCRUD.get_active_dialogue_tg_id(session, user_tg_id))
                keyboard = InlineKeyboardBuilder()
                keyboard.button(text="Да", callback_data=f"confirm_creation_estimation_{user_tg_id}")
                test = f"У вас уже есть оценка по теме: {' '.join(dialogue.title.split()[2:])}.\nЕсли это сообщение связано с предыдущей оценкой товара, просто отправьте его повторно.\nВы уверены, что хотите создать новое обращение для оценки товара?"
                await msg.answer(
                    test,
                    reply_markup=keyboard.as_markup()
                )
                return

    async with SessionLocal() as session:
        user = await UserCRUD.get_user_by_tg_id(user_tg_id)
        if user is None:
            await msg.answer("Что-то не так, нажмите на /start")
            return None
        dialogue_data = DialogueCreate(
            title=title,
            topic=topic_name,
            thread_id=None,
            user_id=user.u_id
        )
        new_dialogue = await DialogueCRUD.create_dialogue(session, dialogue_data)
        await DialogueCRUD.add_message_to_history(session, new_dialogue.d_id, msg)
        return new_dialogue.d_id


async def send_estimate(msg: Message, state: FSMContext) -> None:
    if msg.text in ALL_KEYBOARD:
        await state.clear()
        await msg.answer("Я не понимаю вашего вопроса. Нажмите на кнопку ещё раз")
        return

    user_data = await state.get_data()
    await forwarding_msg(msg, user_data["PRODUCT"])
    await state.clear()


def creating_title_topic(msg: Message):
    if msg.text is not None:
        text = " ".join(msg.text.split()[:8])
        return str(msg.chat.id) + " Оценка " + (text[:110] + "..." if len(text) > 110 else text)
    elif msg.caption is not None:
        text = " ".join(msg.caption.split()[:8])
        return str(msg.chat.id) + " Оценка " + (text[:110] + "..." if len(text) > 110 else text)
    else:
        return str(msg.chat.id) + " " + str(datetime.now().strftime('%H:%M %d.%m.%Y'))


def is_within_working_hours():
    start_time = time(10, 0, 0)
    end_time = time(19, 0, 0)
    return start_time <= datetime.now(TIMEZONE).time() <= end_time
