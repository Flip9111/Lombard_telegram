import re
from datetime import datetime, time

from aiogram import Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.database.crud.dialogue_crud import DialogueCRUD
from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.database.schemas import DialogueCreate, UserCreate
from bot.init.handlers import get_main_btn
from bot.settings import Env, CALL_CMD_ASK_QUESTION, TIMEZONE, CALL_CMD_ESTIMATE, CALL_CMD_RESET_EVALUATIONS, \
    CALL_CMD_NEAREST_OFFICE, CALL_CMD_DIALOGUES
from bot.utils import get_cache
cache = get_cache()

media_group_dialogues: dict[str, int] = {}
fast_ans_overdue_payment = f'Если с момента открытия залога или продления (оплаты процентов) прошло менее 60 дней, вы можете продлить (оплатить проценты) онлайн на нашем <a href="{"https://lombard67.ru/#prolongation" if Env.BOT_NAME == "lombard67bot" else "https://ruslombard.ru/#prolongation"}">сайте</a>. Если все сроки уже вышли, а с момента открытия/оплаты прошло более 60 дней, свяжитесь с офисом в который обращались для уточнения информации.\n\nВы можете найти ближайший офис, нажав "📍 Найти ближайший офис"'
fast_ans_what_handed_over = 'Помимо золотых украшений Вы можете оставить у нас широкий ассортимент техники и электроники:\nСмартфоны, Телефоны, Ноутбуки, Компьютеры, Электроинструменты, Бытовую технику, Телевизоры, Мониторы, Аудиотехнику, Беспроводные наушники, Фото и видеотехнику, а также многое другое...\n\nВы можете предварительно оценить вашу вещь прямо в этом боте по кнопке "💸 Оценить золото / технику"'
fast_ans_information_extension = 'Вы имели ввиду "Уточнить информацию по своему залогу? Если да то пришлите информацию по залогу укажите:\n1) ФИО\n2) Номер телефона\n3) Когда оставляли\n4) В каком офисе\n5) Какая была сумма займа\n'
code_f_overdue_payment = ["не успел", "просрочил платеж", "не успел оплатить", "можно отложить", "отложить", "отложите",
                          "не успеваю", "оплатить"]
code_f_what_handed_over = ["что можно сдать", "что можно оставить"]
code_f_information_extension = ["узнать до какого", "заложено", "уточнить информацию", "по залогу", "уточнить сумму",
                                "продления", "продление", "узнать сумму", "сколько я должен", "отложить",
                                "не успеваю оплатить", "сумму за товар"]


class QuestionSG(StatesGroup):
    MSG = State()


def register_handlers(dp: Dispatcher):
    dp.message.register(hnd_cmd_ask_question, F.text == CALL_CMD_ASK_QUESTION)
    dp.message.register(handler_question, QuestionSG.MSG)
    dp.message.register(hnd_start_ask_question, CommandStart(deep_link=True),
                        F.text.startswith("/start question"))
    # dp.callback_query.register(hnd_it_question, F.data.startswith("it_question")) https://t.me/chantananz_bot?start=question


async def hnd_cmd_ask_question(msg: Message, state: FSMContext):
    async with SessionLocal() as db:
        if await UserCRUD.in_ban_tg(db, msg.from_user.id):
            await msg.answer("Ошибка")
            return
    await msg.answer("Чем я могу помочь?")
    await state.set_state(QuestionSG.MSG)


async def hnd_start_ask_question(msg: Message, state: FSMContext):
    if await UserCRUD.get_user_by_tg_id(msg.from_user.id) is None:
        new_user = UserCreate(
            t_id=msg.from_user.id,
            username=msg.from_user.username,
            first_name=msg.from_user.first_name,
            last_name=msg.from_user.last_name,
        )
        async with SessionLocal() as db:
            await UserCRUD.create_user(db, new_user)
    await msg.answer("Чем я могу помочь?", reply_markup=get_main_btn().as_markup(resize_keyboard=True))
    await state.set_state(QuestionSG.MSG)


# async def hnd_it_question(call: CallbackQuery, state: FSMContext):
#     user_data = await state.get_data()
#     print(user_data)
#     user_text = user_data["question"]
#     user_tg_id = user_data["user_tg_id"]
#     print(user_text, user_tg_id)
#
#     title = creating_title_topic(user_text)
#     topic = await call.bot.create_forum_topic(Env.SUPERGROUP_QUESTIONS, title)
#     d_id = None
#     await call.bot.send_message(text=user_text, chat_id=Env.SUPERGROUP_QUESTIONS, message_thread_id=topic.message_thread_id)
#     await call.message.copy_to(chat_id=Env.SUPERGROUP_QUESTIONS, message_thread_id=topic.message_thread_id)
#     async with SessionLocal() as session:
#         user = await UserCRUD.get_user_by_tg_id(user_tg_id)
#         dialogue_data = DialogueCreate(
#             title=title,
#             topic="question",
#             thread_id=topic.message_thread_id,
#             user_id=user.u_id
#         )
#         new_dialogue = await DialogueCRUD.create_dialogue(session, dialogue_data)
#         d_id = new_dialogue.d_id
#     if d_id is None:
#         return
#     async with SessionLocal() as session:
#         await DialogueCRUD.set_active_dialogue(session, d_id)
#     await call.message.answer("Это очень важный вопрос! Я позову живого человека и мы вместе решим его", )
#     if not is_within_working_hours():
#         await call.message.answer("В данный момент специалисты отдыхают, но ответят на вашу заявку сразу же, как только вернутся на работу.", )
#     await state.clear()


async def handler_question(msg: Message, state: FSMContext):
    if msg.text in [CALL_CMD_ESTIMATE, CALL_CMD_RESET_EVALUATIONS, CALL_CMD_NEAREST_OFFICE, CALL_CMD_DIALOGUES]:
        await state.clear()
        await msg.answer("Я не понимаю вашего вопроса. Нажмите на кнопку ещё раз")
        return

    await forwarding_msg(msg, state)
    await state.clear()


async def forwarding_msg(msg: Message, state: FSMContext) -> None:
    message = msg.text.lower() if msg.text is not None else ""
    fast_ans = ""
    if any(re.search(rf"\b{word}\b", message) for word in code_f_information_extension):
        fast_ans = fast_ans_information_extension
        await msg.answer(fast_ans_information_extension)
    elif any(re.search(rf"\b{word}\b", message) for word in code_f_what_handed_over):  # Что можно сдать
        fast_ans = fast_ans_what_handed_over
        await msg.answer(fast_ans_what_handed_over)
    elif any(re.search(rf"\b{word}\b", message) for word in code_f_overdue_payment):
        await msg.answer(fast_ans_overdue_payment)
        fast_ans = fast_ans_overdue_payment

    d_id, is_new_dialogue = await creating_topic(msg, msg.from_user.id)
    if d_id is None:
        return
    async with SessionLocal() as session:
        await DialogueCRUD.set_active_dialogue(session, d_id)
        if fast_ans and is_new_dialogue:
            dialog = await DialogueCRUD.get_all_dialogue_d_id(session, d_id)
            if dialog is not None:
                note = f"Быстрый ответ\n{fast_ans}"
                if dialog.history:
                    dialog.history += f"\n{note}"
                else:
                    dialog.history = note
                await session.commit()
                await session.refresh(dialog)

    if not is_new_dialogue:
        return

    # await msg.answer("Это очень важный вопрос! Я позову живого человека и мы вместе решим его")

    # if not is_within_working_hours():
    #     await msg.answer(
    #         "В данный момент специалисты отдыхают, но ответят на вашу заявку сразу же, как только вернутся на работу.")


async def creating_topic(msg: Message, user_tg_id: int) -> tuple[int | None, bool]:
    async with SessionLocal() as session:
        current_permission = cache.get(f"user:{user_tg_id}:permissions")
        has_permission = current_permission is not None and current_permission.decode() == "create_chats"
        if not has_permission:
            cache.delete(f"user:{user_tg_id}:permissions")
            if await UserCRUD.recently_created_dialog(session, user_tg_id):
                dialogue = await DialogueCRUD.get_active_dialogue_tg_id(session, user_tg_id)
                if dialogue is not None:
                    keyboard = InlineKeyboardBuilder()
                    keyboard.button(text="Да", callback_data=f"confirm_creation_{user_tg_id}")
                    await msg.answer(
                        f"Похоже, у вас уже есть обращение по теме: {' '.join(dialogue.title.split()[2:])}.\n"
                        f"Если хотите отправить сообщение снова, пришлите его повторно.\n"
                        f"Вы уверены, что хотите создать новое обращение?",
                        reply_markup=keyboard.as_markup()
                    )
                return None, False

        user = await UserCRUD.fetch_user_by_tg_id(session, user_tg_id)
        if user is None:
            await msg.answer("Что-то не так, нажмите на /start")
            return None, False

        group_id = str(msg.media_group_id) if msg.media_group_id is not None else None
        if group_id and group_id in media_group_dialogues:
            dialogue_id = media_group_dialogues[group_id]
            await DialogueCRUD.add_message_to_history(session, dialogue_id, msg)
            return dialogue_id, False

        if group_id and msg.caption is None:
            await msg.answer("⚠️ Я не могу обработать медиагруппу без описания вопроса")
            return None, False

        title = creating_title_topic(msg)
        dialogue_data = DialogueCreate(
            title=title,
            topic="question",
            thread_id=None,
            user_id=user.u_id
        )
        new_dialogue = await DialogueCRUD.create_dialogue(session, dialogue_data)
        await DialogueCRUD.add_message_to_history(session, new_dialogue.d_id, msg)

        if group_id:
            media_group_dialogues[group_id] = new_dialogue.d_id

        return new_dialogue.d_id, True


def creating_title_topic(msg: Message):
    if msg.text is not None:
        text = " ".join(msg.text.split()[:5])
        suffix = text[:110] + "..." if len(text) > 110 else text
        return f"{msg.chat.id} Вопрос {suffix}"
    elif msg.caption is not None:
        text = " ".join(msg.caption.split()[:5])
        suffix = text[:110] + "..." if len(text) > 110 else text
        return f"{msg.chat.id} Вопрос {suffix}"
    else:
        return str(msg.chat.id) + " " + str(datetime.now().strftime('%H:%M %d.%m.%Y'))


def is_within_working_hours():
    start_time = time(10, 0, 0)
    end_time = time(19, 0, 0)
    return start_time <= datetime.now(TIMEZONE).time() <= end_time
