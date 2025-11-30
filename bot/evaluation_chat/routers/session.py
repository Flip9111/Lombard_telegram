import json
import hashlib
from datetime import datetime

from aiogram import Router, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.enums import ParseMode
from loguru import logger
from sqlalchemy import select

from bot.database.database import SessionLocal, EvaluationSession, User
from bot.database.crud.evaluation_crud import EvaluationSessionCRUD
from bot.database.crud.user_crud import UserCRUD
from bot.database.crud.evaluation_message_crud import EvaluationMessageCRUD
from bot.settings import Env, TIMEZONE, CALL_CMD_MANAGE_EVALUATIONS, CALL_CMD_RESET_EVALUATIONS, CALL_CMD_VIEW_HISTORY
from bot.evaluation_chat.routers.common import (
    cache, EvaluationSetupStates, RESTORE_COMMAND_PATTERN,
    SESSION_CHOICE_CALLBACK_PREFIX, SESSION_CANCEL_CALLBACK_PREFIX,
    PAUSE_TOGGLE_CALLBACK_PREFIX, PAUSE_RESUME_ALL_CALLBACK,
    FINISH_CALLBACK_PREFIX, RESTORE_CALLBACK_PREFIX, RESTORE_CONFIRM_CALLBACK_PREFIX,
    MANUAL_CANCEL_WORDS, START_ASSESSMENT_CALLBACK,
    _paused_sessions_key, _load_paused_sessions, _save_paused_sessions,
    _store_pending_message, _load_pending_message, _delete_pending_message,
    _truncate_label, _build_session_choice_markup, _format_pause_overview,
    _build_pause_management_markup, _format_session_summary, _send_history_text,
    _text_is_view_history, _role_to_label, _format_datetime,
    _compose_item_label, _compose_lot_label, _generate_lot_code,
    _append_control_buttons, CANCEL_CALLBACK
)

router = Router(name="evaluation_session")

@router.message(F.chat.type == "private", F.text.casefold() == "начать оценку")
async def start_evaluation(message: Message, state: FSMContext):
    await state.clear()

    logger.info("Пользователь %s инициирует оценку", message.from_user.id)
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        
        is_allowed = False
        if user:
            is_allowed = user.role in {"operator", "admin"} or message.from_user.id in Env.ADMIN_IDS
        else:
            is_allowed = message.from_user.id in Env.ADMIN_IDS
        
        if not is_allowed:
            await message.answer("Команда доступна только операторам и администраторам.")
            return

        if user is None and message.from_user.id in Env.ADMIN_IDS:
             from bot.database.schemas import UserCreate
             new_user = UserCreate(
                 t_id=message.from_user.id,
                 username=message.from_user.username,
                 first_name=message.from_user.first_name or "Admin",
                 last_name=message.from_user.last_name,
             )
             await UserCRUD.create_user(session, new_user)
             user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        
        if user:
            operator_id = user.u_id
            operator_role = user.role
        else:
            return

    from bot.evaluation_chat.routers.selection import _build_category_keyboard
    
    markup, categories = await _build_category_keyboard(parent_id=None, has_parent=False)
    if not categories:
        await message.answer(
            "Справочник категорий пуст. Обратитесь к администратору, чтобы добавить товары для оценки."
        )
        await state.clear()
        return

    await state.set_state(EvaluationSetupStates.choosing_category)
    await state.update_data(
        operator_id=operator_id,
        operator_role=operator_role,
        operator_tg=message.from_user.id,
        category_path=[],
    )

    await message.answer(
        "Перед началом оценки выберите, что именно оценивается.\nСначала укажите категорию:",
        reply_markup=markup,
    )

@router.callback_query(
    StateFilter(
        EvaluationSetupStates.choosing_category,
        EvaluationSetupStates.choosing_brand,
        EvaluationSetupStates.choosing_model,
        EvaluationSetupStates.choosing_template,
        EvaluationSetupStates.typing_custom_name,
    ),
    F.data == CANCEL_CALLBACK,
)
async def handle_setup_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("Создание оценки отменено.")
    await callback.answer()

@router.message(F.chat.type == "private", F.text.casefold() == "завершить оценку")
async def finish_evaluation(message: Message):
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        if user is None or user.role not in {"operator", "evaluator", "admin"}:
            await message.answer("Команда доступна только участникам оценки.")
            return
        if user.role in {"operator", "admin"}:
            session_records = await EvaluationSessionCRUD.list_pending_or_active_for_operator(session, user.u_id)
        else:
            session_records = await EvaluationSessionCRUD.list_active_for_user(session, user)

    if not session_records:
        await message.answer("У вас нет активных оценок.")
        return

    if len(session_records) == 1:
        session_id = session_records[0].id
        success, actor_text, markup, meta = await _close_session_for_user(session_id, message.from_user.id)
        if not success:
            await message.answer(actor_text)
            return
        await message.answer(actor_text, reply_markup=markup)
        # Notify logic would be here
        return

    builder = InlineKeyboardBuilder()
    for record in session_records:
        button_text = f"#{record.id} {_truncate_label(record.lot_label)}"
        builder.button(text=button_text, callback_data=f"{FINISH_CALLBACK_PREFIX}{record.id}")
    builder.adjust(1)
    await message.answer(
        "У вас несколько активных оценок. Выберите, какую завершить:",
        reply_markup=builder.as_markup(),
    )

# Helpers need to be included for finish_evaluation to work
async def _close_session_for_user(session_id: int, actor_tg_id: int) -> tuple[bool, str, InlineKeyboardMarkup | None, dict | None]:
    async with SessionLocal() as session:
        session.expire_on_commit = False
        user = await UserCRUD.fetch_user_by_tg_id(session, actor_tg_id)
        if user is None: 
            return False, "Пользователь не найден", None, None
            
        session_record = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not session_record:
            return False, "Сессия не найдена", None, None
            
        await EvaluationSessionCRUD.close_request(session, session_record)
        return True, "Оценка завершена", None, None

async def _finalize_evaluation_setup(
    source_message: Message,
    state: FSMContext,
    *,
    model_id: int | None,
    custom_item_name: str | None,
    template_data: dict | None = None,
    filled_attributes: dict | None = None,
    filled_defect_tabs: dict | None = None,
) -> None:
    data = await state.get_data()
    operator_id = data.get("operator_id")
    
    if operator_id is None:
        await source_message.answer("Не удалось определить оператора. Начните заново.")
        await state.clear()
        return

    category_path: list[dict] = list(data.get("category_path", []))
    category_id = category_path[-1]["id"] if category_path else None
    brand_id = data.get("selected_brand")
    
    item_label = _compose_item_label(category_path, data.get("selected_brand_name"), data.get("selected_model_name") if model_id else None, custom_item_name)
    started_at = datetime.now(TIMEZONE)
    lot_label = _compose_lot_label(item_label, started_at)
    lot_code = _generate_lot_code(item_label, started_at)

    async with SessionLocal() as session:
        session.expire_on_commit = False
        request = await EvaluationSessionCRUD.create_request(
            session, operator_id, lot_code=lot_code, lot_label=lot_label,
            category_id=category_id, brand_id=brand_id, model_id=model_id,
            custom_item_name=custom_item_name,
        )
        request_id = request.id
        evaluators = await UserCRUD.get_users_by_role(session, "evaluator")
        evaluators_data = [{"t_id": ev.t_id, "in_ban": ev.in_ban} for ev in evaluators]
        
        if filled_attributes or filled_defect_tabs:
            evaluation_details = {
                "template_data": template_data,
                "filled_attributes": filled_attributes or {},
                "filled_defect_tabs": filled_defect_tabs or {},
            }
            await EvaluationMessageCRUD.create_message(
                session, request_id, "system", source_message.from_user.id, "system",
                f"[EVALUATION_DATA] {json.dumps(evaluation_details, ensure_ascii=False)}"
            )

    await state.clear()
    await source_message.answer(f"Запрос на оценку создан.\nЛот: {lot_label}\nКод: {lot_code}\nЖдите оценщика.")

    if not evaluators_data:
        return

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Принять оценку", callback_data=f"evaluation_accept_{request_id}")
    builder.adjust(1)
    
    for evaluator in evaluators_data:
        if evaluator["in_ban"] or not evaluator["t_id"]: continue
        try:
            await source_message.bot.send_message(
                evaluator["t_id"],
                f"🔔 <b>Новый запрос на оценку</b>.\nНажмите кнопку ниже:",
                reply_markup=builder.as_markup(),
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass
