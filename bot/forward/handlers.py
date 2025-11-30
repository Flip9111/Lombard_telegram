from datetime import datetime, timedelta

from aiogram import Dispatcher, F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.enums import ContentType
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, InlineKeyboardButton, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.database.crud.dialogue_crud import DialogueCRUD
from bot.database.crud.evaluation_crud import EvaluationSessionCRUD
from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.evaluation_chat.handlers import EvaluationSetupStates, EvaluatorAssessmentStates
from bot.question.handlers import forwarding_msg
from bot.settings import CALL_CMD_DIALOGUES, CALL_CMD_ESTIMATE, CALL_CMD_RESET_EVALUATIONS
from bot.utils import get_cache


cache = get_cache()


def register_handlers(dp: Dispatcher):
    dp.message.register(hnd_cmd_dialogues, F.text == CALL_CMD_DIALOGUES)
    dp.callback_query.register(callback_set_active_dialogue, F.data.startswith("set_active_dialogue_"))

    dp.message.register(get_msg_private, F.content_type.in_([ContentType.TEXT,
                                                             ContentType.PHOTO,
                                                             ContentType.VIDEO,
                                                             ContentType.AUDIO,
                                                             ContentType.ANIMATION,
                                                             ContentType.DOCUMENT,
                                                             ContentType.VOICE,
                                                             ContentType.STICKER,
                                                             ContentType.VIDEO_NOTE]), F.chat.type == "private")


async def create_dialogue_keyboard(dialogues):
    builder = InlineKeyboardBuilder()
    for dialogue in dialogues:
        builder.row(InlineKeyboardButton(text=f"Диалог {dialogue.d_id}", callback_data=f"set_active_dialogue_{dialogue.d_id}"))
    return builder


async def callback_set_active_dialogue(callback: CallbackQuery):
    dialogue_id = int(callback.data.split("_")[-1])
    async with SessionLocal() as session:
        dialogue = await DialogueCRUD.get_dialogue_by_id(session, dialogue_id)
        if dialogue is None:
            await callback.answer("Диалог не найден", show_alert=True)
            return
        await DialogueCRUD.set_active_dialogue(session, dialogue.d_id)
    await callback.answer("Диалог активирован")
    await callback.message.delete()


async def get_msg_private(msg: Message, state: FSMContext):
    # Пропускаем документы - они обрабатываются в template_import
    if msg.content_type == ContentType.DOCUMENT:
        raise SkipHandler()
    
    if msg.text in {CALL_CMD_ESTIMATE, CALL_CMD_RESET_EVALUATIONS}:
        raise SkipHandler()
    
    # Пропускаем команды, начинающиеся с /
    if msg.text and msg.text.startswith("/"):
        raise SkipHandler()
    
    # Пропускаем сообщения, если пользователь находится в процессе заполнения карточки товара
    # (состояния из evaluation_chat)
    current_state = await state.get_state()
    if current_state:
        # Проверяем, находится ли пользователь в состоянии заполнения атрибутов или карточки
        # Используем прямое сравнение с классами состояний
        state_name = str(current_state)
        evaluation_states = [
            EvaluationSetupStates.filling_attribute,
            EvaluationSetupStates.filling_card,
            EvaluationSetupStates.filling_defects,
            EvaluationSetupStates.waiting_ai_photo,
            EvaluationSetupStates.waiting_deepseek_photo,
            EvaluationSetupStates.choosing_category,
            EvaluationSetupStates.choosing_brand,
            EvaluationSetupStates.choosing_model,
            EvaluationSetupStates.choosing_template,
            EvaluationSetupStates.typing_custom_name,
            EvaluationSetupStates.choosing_defect_tab,
            EvaluationSetupStates.viewing_criteria_list,
            EvaluationSetupStates.choosing_criterion_option,
            EvaluationSetupStates.waiting_defect_photo,
            EvaluationSetupStates.waiting_optional_photo,
            EvaluationSetupStates.adding_custom_defect,
            EvaluationSetupStates.waiting_custom_defect_description,
            EvaluationSetupStates.waiting_custom_defect_photo,
            # Состояния оценщика (кроме in_chat_mode)
            EvaluatorAssessmentStates.waiting_base_price,
            EvaluatorAssessmentStates.assessing_defects,
            EvaluatorAssessmentStates.waiting_defect_deduction,
            EvaluatorAssessmentStates.waiting_defect_comment,
            EvaluatorAssessmentStates.waiting_evaluator_photo,
        ]
        # Проверяем прямое совпадение состояния
        if current_state in evaluation_states:
            raise SkipHandler()
        # Также проверяем строковое представление (на случай разных форматов)
        state_name_lower = state_name.lower()
        evaluation_state_names = [
            "filling_attribute",
            "filling_card",
            "filling_defects",
            "waiting_ai_photo",
            "waiting_deepseek_photo",
            "choosing_category",
            "choosing_brand",
            "choosing_model",
            "choosing_template",
            "typing_custom_name",
            "choosing_defect_tab",
            "viewing_criteria_list",
            "choosing_criterion_option",
            "waiting_defect_photo",
            "waiting_optional_photo",
            "adding_custom_defect",
            "waiting_custom_defect_description",
            "waiting_custom_defect_photo",
            # Состояния оценщика (кроме in_chat_mode)
            "waiting_base_price",
            "assessing_defects",
            "waiting_defect_deduction",
            "waiting_defect_comment",
            "waiting_evaluator_photo",
        ]
        if any(eval_state in state_name_lower for eval_state in evaluation_state_names):
            raise SkipHandler()
    
    async with SessionLocal() as session:
        if await UserCRUD.in_ban_tg(session, msg.from_user.id):
            await msg.answer("Ошибка")
            return
        
        # Проверяем, участвует ли пользователь в активной оценке
        user = await UserCRUD.fetch_user_by_tg_id(session, msg.from_user.id)
        if user:
            active_evaluation = await EvaluationSessionCRUD.get_active_for_user(session, user)
            if active_evaluation:
                raise SkipHandler()
        
        dialogue = (await DialogueCRUD.get_active_dialogue_tg_id(session, msg.from_user.id))
        if dialogue is None:
            await forwarding_msg(msg, state)
            await state.clear()
            return
        two_hours_ago = datetime.now(dialogue.creation_time.tzinfo) - timedelta(hours=2)
        if dialogue is None or dialogue.creation_time < two_hours_ago:
            async with SessionLocal() as session:
                dialogues = (await DialogueCRUD.get_all_dialogue_tg_id(session, msg.from_user.id))
            await msg.answer("Я не понимаю вашего запроса. \nВыберете диалог куда будут отправляться сообщения:",
                             reply_markup=(await create_dialogue_keyboard(dialogues)).as_markup())
            return
        await DialogueCRUD.add_message_to_history(session, dialogue.d_id, msg)


async def hnd_cmd_dialogues(msg: Message):
    async with SessionLocal() as session:
        dialogues = (await DialogueCRUD.get_all_dialogue_tg_id(session, msg.from_user.id))
    if dialogues is None or len(dialogues) == 0:
        await msg.answer("У вас нет диалогов. Отправите на оценку товар или задайте вопрос")
        return

    await msg.answer("Выберете диалог куда будут отправляться сообщения",
                     reply_markup=(await create_dialogue_keyboard(dialogues)).as_markup())


def register_forward(dp: Dispatcher):
    register_handlers(dp)
