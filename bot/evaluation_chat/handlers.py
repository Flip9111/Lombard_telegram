import base64
import hashlib
import html
import json
import os
import re
import uuid
import io
import asyncio
import aiohttp
from datetime import datetime, timedelta
from pathlib import Path
from PIL import Image

from aiogram import Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.enums import ParseMode
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger

from sqlalchemy import select

from bot.database.crud.evaluation_crud import EvaluationSessionCRUD
from bot.database.crud.evaluation_message_crud import EvaluationMessageCRUD
from bot.database.crud.user_crud import UserCRUD
from bot.database.crud.item_evaluation_crud import ItemEvaluationCRUD, DeviceCRUD
from bot.database.database import Brand, Category, Model, SessionLocal, EvaluationMessage, EvaluationSession, ItemTemplate, User
from bot.database.item_template_loader import ItemTemplateLoader
from bot.json_templates.template_loader import TemplateLoader
from bot.json_evaluations.evaluation_handler import EvaluationHandler
from bot.settings import Env, TEMPLATES_DIR, ALL_KEYBOARD
from bot.settings import CALL_CMD_MANAGE_EVALUATIONS, CALL_CMD_RESET_EVALUATIONS, CALL_CMD_VIEW_HISTORY, TIMEZONE
from bot.utils.cache import get_cache
from bot.evaluation_chat.exporter import build_models_export_payload


RESTORE_COMMAND_PATTERN = re.compile(r"^\s*восстановить\s+оценку\s+([A-Za-z0-9\-]+)\s*$", re.IGNORECASE)
CATEGORY_CALLBACK_PREFIX = "eval_cat:"
BRAND_CALLBACK_PREFIX = "eval_brand:"
MODEL_CALLBACK_PREFIX = "eval_model:"
TEMPLATE_CALLBACK_PREFIX = "eval_template:"
TEMPLATE_OTHER_CALLBACK = "eval_template_other"
BACK_CALLBACK = "eval_back"
CANCEL_CALLBACK = "eval_cancel"
FILL_ATTR_CALLBACK_PREFIX = "fill_attr:"
EDIT_ATTR_CALLBACK_PREFIX = "edit_attr:"
AI_FILL_CALLBACK = "ai_fill_attributes"
DEEPSEEK_FILL_CALLBACK = "deepseek_fill_attributes"
DEFECT_TAB_CALLBACK_PREFIX = "defect_tab:"
DEFECT_CRITERION_CALLBACK_PREFIX = "defect_crit:"
DEFECT_OPTION_CALLBACK_PREFIX = "defect_opt:"
ADD_CUSTOM_DEFECT_CALLBACK = "add_custom_defect"
ATTACH_PHOTO_CALLBACK = "attach_photo"
SKIP_PHOTO_CALLBACK = "skip_photo"
START_ASSESSMENT_CALLBACK = "start_assessment"
SKIP_DEFECT_COMMENT_CALLBACK = "skip_defect_comment"
SKIP_DEFECT_PHOTO_CALLBACK = "skip_defect_photo"
ENABLE_CHAT_CALLBACK = "enable_chat"
SEND_TO_CHAT_CALLBACK_PREFIX = "send_to_chat:"
RESTORE_CALLBACK_PREFIX = "evaluation_restore:"
RESTORE_CONFIRM_CALLBACK_PREFIX = "evaluation_restore_confirm:"
MANUAL_CANCEL_WORDS = {"отмена", "cancel"}
SESSION_CHOICE_CALLBACK_PREFIX = "evaluation_send:"
SESSION_CANCEL_CALLBACK_PREFIX = "evaluation_send_cancel:"
PAUSE_TOGGLE_CALLBACK_PREFIX = "evaluation_pause_toggle:"
PAUSE_RESUME_ALL_CALLBACK = "evaluation_pause_resume_all"
FINISH_CALLBACK_PREFIX = "evaluation_finish:"
PAUSED_SESSIONS_TTL = 60 * 60 * 24 * 7
PENDING_MESSAGE_TTL = 60 * 10

router = Router(name="evaluation_chat")
cache = get_cache()


def _paused_sessions_key(user_tg: int) -> str:
    return f"evaluation:paused:{user_tg}"


def _pending_message_key(token: str) -> str:
    return f"evaluation:pending:{token}"


def _load_paused_sessions(user_tg: int) -> set[int]:
    raw = cache.get(_paused_sessions_key(user_tg))
    if raw is None:
        return set()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="ignore")
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return set()
    return {int(session_id) for session_id in data}


def _save_paused_sessions(user_tg: int, paused_sessions: set[int]) -> None:
    key = _paused_sessions_key(user_tg)
    if paused_sessions:
        cache.setex(key, PAUSED_SESSIONS_TTL, json.dumps(sorted(paused_sessions)))
    else:
        cache.delete(key)


def _store_pending_message(data: dict) -> str:
    token = uuid.uuid4().hex[:12]
    cache.setex(_pending_message_key(token), PENDING_MESSAGE_TTL, json.dumps(data))
    return token


def _load_pending_message(token: str) -> dict | None:
    raw = cache.get(_pending_message_key(token))
    if raw is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="ignore")
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None


def _delete_pending_message(token: str) -> None:
    cache.delete(_pending_message_key(token))


def _truncate_label(text: str, limit: int = 48) -> str:
    sanitized = " ".join(text.split())
    return sanitized if len(sanitized) <= limit else f"{sanitized[: limit - 1]}…"


def _text_matches_command(text: str | None, command: str) -> bool:
    if text is None:
        return False
    return text.strip().casefold() == command.casefold()


def _text_is_view_history(text: str | None) -> bool:
    return _text_matches_command(text, CALL_CMD_VIEW_HISTORY)


def _build_session_choice_markup(token: str, sessions: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for session in sessions:
        button_text = f"#{session['id']} {_truncate_label(session['lot_label'])}"
        builder.button(
            text=button_text,
            callback_data=f"{SESSION_CHOICE_CALLBACK_PREFIX}{token}:{session['id']}",
        )
    builder.button(text="Отменить отправку", callback_data=f"{SESSION_CANCEL_CALLBACK_PREFIX}{token}")
    builder.adjust(1)
    return builder.as_markup()


def _format_pause_overview(sessions: list[dict], paused_sessions: set[int]) -> str:
    if not sessions:
        return "У вас нет активных оценок."
    lines = ["Состояние ваших активных оценок:"]
    for session in sessions:
        status = "на паузе" if session["id"] in paused_sessions else "активна"
        lines.append(f"- #{session['id']} { _truncate_label(session['lot_label']) } — {status}")
    lines.append("Нажмите на кнопку, чтобы переключить паузу для выбранной оценки.")
    return "\n".join(lines)


def _build_pause_management_markup(sessions: list[dict], paused_sessions: set[int]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for session in sessions:
        is_paused = session["id"] in paused_sessions
        icon = "▶️" if is_paused else "⏸️"
        button_text = f"{icon} #{session['id']} {_truncate_label(session['lot_label'])}"
        builder.button(
            text=button_text,
            callback_data=f"{PAUSE_TOGGLE_CALLBACK_PREFIX}{session['id']}",
        )
    if paused_sessions:
        builder.button(text="▶️ Возобновить все", callback_data=PAUSE_RESUME_ALL_CALLBACK)
    builder.adjust(1)
    return builder.as_markup()


def _status_to_label(status: str) -> str:
    mapping = {
        EvaluationSessionCRUD.STATUS_PENDING: "Ожидание",
        EvaluationSessionCRUD.STATUS_ACTIVE: "Активна",
        EvaluationSessionCRUD.STATUS_CLOSED: "Завершена",
    }
    return mapping.get(status, status)


def _format_datetime(dt: datetime | None) -> str:
    if dt is None:
        return "-"
    try:
        if dt.tzinfo is None:
            dt_local = TIMEZONE.localize(dt)
        else:
            dt_local = dt.astimezone(TIMEZONE)
    except Exception:  # pragma: no cover - защитный блок
        dt_local = dt
    return dt_local.strftime("%d.%m.%Y %H:%M")


def _split_text_into_chunks(text: str, limit: int = 3500) -> list[str]:
    if len(text) <= limit:
        return [text]
    lines = text.split("\n")
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in lines:
        line_len = len(line) + 1  # плюс перевод строки
        if current and current_len + line_len > limit:
            chunks.append("\n".join(current))
            current = [line]
            current_len = line_len
        else:
            current.append(line)
            current_len += line_len
    if current:
        chunks.append("\n".join(current))
    return chunks


def _format_session_summary(session) -> str:
    updated_at = _format_datetime(session.updated_at)
    status_label = _status_to_label(session.status)
    return f"#{session.id} [{status_label}] {session.lot_label} (обновлена {updated_at})"


def _format_history_entry(record) -> str:
    timestamp = _format_datetime(record.created_at)
    role_label = _role_to_label(record.sender_role)
    if record.message_type == "text" and record.text:
        content = record.text
    elif record.text:
        content = f"[{record.message_type}] {record.text}"
    elif record.file_id:
        content = f"[{record.message_type}] file_id={record.file_id}"
    else:
        content = f"[{record.message_type}] (без содержимого)"
    return f"{timestamp} {role_label}: {content}"


async def _send_history_text(message: Message, text: str) -> None:
    for chunk in _split_text_into_chunks(text):
        await message.answer(chunk)


class EvaluationSetupStates(StatesGroup):
    choosing_category = State()
    choosing_brand = State()
    choosing_model = State()
    choosing_template = State()  # Выбор шаблона из ItemTemplate
    typing_custom_name = State()
    filling_card = State()  # Заполнение карточки товара (атрибуты, дефекты)
    filling_attribute = State()  # Заполнение конкретного атрибута
    filling_defects = State()  # Заполнение дефектов
    choosing_defect_tab = State()  # Выбор вкладки дефектов
    viewing_criteria_list = State()  # Просмотр списка критериев в вкладке
    choosing_criterion_option = State()  # Выбор опции для критерия
    waiting_defect_photo = State()  # Ожидание фото для дефекта (обязательное)
    waiting_optional_photo = State()  # Ожидание фото для дефекта (опциональное)
    adding_custom_defect = State()  # Добавление пользовательского дефекта
    waiting_custom_defect_description = State()  # Ожидание описания дефекта
    waiting_custom_defect_photo = State()  # Ожидание фото для пользовательского дефекта
    waiting_ai_photo = State()  # Ожидание фото для AI-заполнения
    waiting_deepseek_photo = State()  # Ожидание фото для Deepseek-заполнения


# Состояния для оценщика
class EvaluatorAssessmentStates(StatesGroup):
    waiting_base_price = State()  # Ожидание базовой цены
    assessing_defects = State()  # Оценка дефектов
    waiting_defect_deduction = State()  # Ожидание вычета за дефект
    waiting_defect_comment = State()  # Ожидание комментария к дефекту
    waiting_evaluator_photo = State()  # Ожидание фото от оценщика
    in_chat_mode = State()  # Режим чата с оператором


class AdminHistoryStates(StatesGroup):
    waiting_for_session_id = State()


class AdminExportStates(StatesGroup):
    waiting_for_model_ids = State()


async def _process_model_ids_export(message: Message, model_ids_text: str, state: FSMContext) -> None:
    """Обрабатывает экспорт моделей по переданным ID"""
    parts = re.split(r"[,\s]+", model_ids_text)
    invalid_tokens: list[str] = []
    model_ids: list[int] = []
    for part in parts:
        if not part:
            continue
        try:
            model_ids.append(int(part))
        except ValueError:
            invalid_tokens.append(part)

    if invalid_tokens:
        await message.answer(
            "Не удалось распознать следующие значения как ID моделей: "
            + ", ".join(invalid_tokens)
        )
        return

    if not model_ids:
        await message.answer("Не найдено ни одного ID модели. Попробуйте снова или отправьте «Отмена».")
        return

    logger.info(f"Export models: processing {len(model_ids)} model IDs: {model_ids}")
    try:
        async with SessionLocal() as session:
            session.expire_on_commit = False
            user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
            if user is None or user.role != "admin":
                await state.clear()
                await message.answer("Команда доступна только администраторам.")
                return
            payload, missing_ids = await build_models_export_payload(session, model_ids)

        models_data = payload.get("models", [])
        logger.info(f"Export models: found {len(models_data)} models, missing IDs: {missing_ids}")
        if not models_data:
            response = "По указанным ID модели не найдены."
            if missing_ids:
                response += f" Пропущенные ID: {', '.join(str(mid) for mid in missing_ids)}."
            await message.answer(response)
            await state.clear()
            return

        json_bytes = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        filename = f"models_export_{datetime.now(TIMEZONE).strftime('%Y%m%d_%H%M%S')}.json"
        document = BufferedInputFile(json_bytes, filename=filename)

        caption_lines = [f"Экспортировано моделей: {len(models_data)}."]
        if missing_ids:
            caption_lines.append(f"Пропущены ID: {', '.join(str(mid) for mid in missing_ids)}.")

        logger.info(f"Export models: sending JSON file with {len(json_bytes)} bytes")
        await message.answer_document(document, caption="\n".join(caption_lines))
        await state.clear()
        logger.info(f"Export models: successfully completed for user {message.from_user.id}")
    except Exception as e:
        logger.error(f"Export models: error occurred: {e}", exc_info=True)
        await message.answer(f"Произошла ошибка при экспорте: {str(e)}")
        await state.clear()


@router.message(Command("export_models"), F.chat.type == "private")
async def start_models_export(message: Message, state: FSMContext):
    logger.info(f"Export models command received from user {message.from_user.id}")
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        if user is None or user.role != "admin":
            logger.warning(f"Export models: user {message.from_user.id} is not admin (role={user.role if user else None})")
            await message.answer("Команда доступна только администраторам.")
            return

    # Проверяем, есть ли ID моделей в команде
    command_args = message.text.split(maxsplit=1)
    if len(command_args) > 1:
        # ID переданы сразу в команде
        model_ids_text = command_args[1]
        logger.info(f"Export models: model IDs provided in command: {model_ids_text}")
        await _process_model_ids_export(message, model_ids_text, state)
        return

    logger.info(f"Export models: requesting model IDs from admin {message.from_user.id}")
    await message.answer(
        "Отправьте ID моделей через пробел или запятую (например: 101 102 205).\n"
        "Для отмены отправьте «Отмена».\n\n"
        "Или используйте команду: /export_models 101 102 205"
    )
    await state.set_state(AdminExportStates.waiting_for_model_ids)


@router.message(
    StateFilter(AdminExportStates.waiting_for_model_ids),
    F.chat.type == "private",
)
async def handle_models_export(message: Message, state: FSMContext):
    logger.info(f"Export models: received model IDs from user {message.from_user.id}")
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пожалуйста, укажите ID моделей или «Отмена».")
        return

    if text.casefold() in MANUAL_CANCEL_WORDS:
        await state.clear()
        await message.answer("Экспорт отменён.")
        return

    await _process_model_ids_export(message, text, state)


async def _list_categories(parent_id: int | None) -> list[tuple[int, str]]:
    stmt = select(Category.id, Category.name)
    if parent_id is None:
        stmt = stmt.where(Category.parent_id.is_(None))
    else:
        stmt = stmt.where(Category.parent_id == parent_id)
    stmt = stmt.order_by(Category.name)
    async with SessionLocal() as session:
        result = await session.execute(stmt)
        return [(row.id, row.name) for row in result]


async def _list_brands_for_category(category_id: int) -> list[tuple[int, str]]:
    stmt = (
        select(Brand.id, Brand.name)
        .join(Model, Model.brand_id == Brand.id)
        .where(Model.category_id == category_id)
        .group_by(Brand.id, Brand.name)
        .order_by(Brand.name)
    )
    async with SessionLocal() as session:
        result = await session.execute(stmt)
        return [(row.id, row.name) for row in result]


async def _list_models_for_brand(category_id: int, brand_id: int) -> list[tuple[int, str]]:
    stmt = (
        select(Model.id, Model.model_name)
        .where(Model.category_id == category_id)
        .where(Model.brand_id == brand_id)
        .order_by(Model.model_name)
    )
    async with SessionLocal() as session:
        result = await session.execute(stmt)
        return [(row.id, row.model_name) for row in result]


async def _category_has_models(category_id: int) -> bool:
    stmt = select(Model.id).where(Model.category_id == category_id).limit(1)
    async with SessionLocal() as session:
        result = await session.execute(stmt)
        return result.scalar_one_or_none() is not None


async def _fetch_category(category_id: int) -> Category | None:
    stmt = select(Category).where(Category.id == category_id)
    async with SessionLocal() as session:
        result = await session.execute(stmt)
        return result.scalars().first()


async def _resolve_lot_code_by_session_id(session_id: int) -> str | None:
    async with SessionLocal() as session:
        record = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if record is None:
            return None
        return record.lot_code


async def _start_filling_card(message: Message, state: FSMContext, template: dict) -> None:
    """Начать заполнение карточки товара - показываем все атрибуты сразу"""
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    
    if product_attributes:
        # Показываем список всех атрибутов с кнопками
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(message, state, template)
    else:
        # Нет атрибутов для заполнения, сразу показываем сводку
        await _show_card_summary(message, state, template)


async def _show_attributes_list(message: Message, state: FSMContext, template: dict) -> None:
    """Показать список всех атрибутов для заполнения с кнопками"""
    user_id = message.from_user.id if hasattr(message, 'from_user') and message.from_user else "unknown"
    data = await state.get_data()
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    filled_attributes = data.get("filled_attributes", {})
    template_title = basic_info.get("title", "Без названия")
    
    logger.info(f"[USER_ACTION] Показываю список атрибутов пользователю {user_id} для шаблона '{template_title}'")
    logger.info(f"[USER_ACTION] Заполнено атрибутов: {len(filled_attributes)}, всего атрибутов: {len(product_attributes)}")
    
    # Формируем текст с информацией о заполненных атрибутах
    text_lines = [f"📋 <b>Заполнение карточки товара: {template_title}</b>\n"]
    
    if filled_attributes:
        text_lines.append("✅ <b>Заполненные атрибуты:</b>")
        for attr in product_attributes:
            attr_name = attr.get("name", "")
            if attr_name in filled_attributes:
                value = filled_attributes[attr_name]
                text_lines.append(f"• <b>{attr_name}</b>: {value}")
        text_lines.append("")
    
    # Показываем незаполненные атрибуты
    unfilled = []
    for attr in product_attributes:
        attr_name = attr.get("name", "")
        if attr_name not in filled_attributes or not filled_attributes[attr_name]:
            is_required = attr.get("is_required", False)
            required_mark = " ⚠️ (обязательно)" if is_required else ""
            unfilled.append((attr_name, is_required, required_mark))
    
    if unfilled:
        text_lines.append("📝 <b>Атрибуты для заполнения:</b>")
        for attr_name, is_required, required_mark in unfilled:
            text_lines.append(f"• {attr_name}{required_mark}")
    
    # Строим клавиатуру с кнопками для каждого атрибута
    builder = InlineKeyboardBuilder()
    
    # Кнопки для заполнения незаполненных атрибутов
    for attr_name, is_required, required_mark in unfilled:
        button_text = f"📝 {attr_name}"
        if is_required:
            button_text = f"⚠️ {attr_name} (обязательно)"
        builder.button(text=button_text, callback_data=f"{FILL_ATTR_CALLBACK_PREFIX}{attr_name}")
    
    # Кнопки для редактирования заполненных атрибутов
    if filled_attributes:
        for attr in product_attributes:
            attr_name = attr.get("name", "")
            if attr_name in filled_attributes and filled_attributes[attr_name]:
                builder.button(text=f"✏️ Изменить: {attr_name}", callback_data=f"{EDIT_ATTR_CALLBACK_PREFIX}{attr_name}")
    
    # Кнопки AI-заполнения
    builder.button(text="🤖 Perplexity AI", callback_data=AI_FILL_CALLBACK)
    builder.button(text="🧠 DeepSeek AI (OCR)", callback_data=DEEPSEEK_FILL_CALLBACK)
    
    # Кнопки управления
    builder.button(text="✅ Завершить заполнение", callback_data="finish_filling")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    
    builder.adjust(1)
    
    await message.answer(
        "\n".join(text_lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


async def _prompt_fill_attribute(message: Message, state: FSMContext, template: dict, attr_name: str) -> None:
    """Запросить заполнение конкретного атрибута"""
    logger.info(f"[FILL_ATTR] Запрос заполнения атрибута: {attr_name}")
    
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    data = await state.get_data()
    filled_attributes = data.get("filled_attributes", {})
    
    # Находим атрибут
    current_attr = None
    for attr in product_attributes:
        if attr.get("name") == attr_name:
            current_attr = attr
            break
    
    if not current_attr:
        logger.error(f"[FILL_ATTR] Атрибут {attr_name} не найден в шаблоне")
        await message.answer("Ошибка: атрибут не найден.")
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(message, state, template)
        return
    
    is_required = current_attr.get("is_required", False)
    required_mark = " (обязательно)" if is_required else ""
    current_value = filled_attributes.get(attr_name, "")
    value_text = f"\nТекущее значение: <b>{current_value}</b>" if current_value else ""
    
    builder = InlineKeyboardBuilder()
    if not is_required:
        builder.button(text="⏭️ Пропустить", callback_data=f"skip_attr:{attr_name}")
    builder.button(text="⬅️ Назад к списку", callback_data="back_to_attributes_list")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    # Сохраняем имя атрибута и переключаем состояние
    await state.update_data(current_filling_attribute=attr_name)
    await state.set_state(EvaluationSetupStates.filling_attribute)
    
    # Проверяем, что состояние установлено
    current_state = await state.get_state()
    logger.info(f"[FILL_ATTR] Состояние установлено: {current_state}, атрибут: {attr_name}")
    
    prompt_text = f"Заполните атрибут: <b>{attr_name}</b>{required_mark}{value_text}\n\n"
    if is_required:
        prompt_text += "Введите значение (обязательное поле):"
    else:
        prompt_text += "Введите значение или нажмите 'Пропустить':"
    
    await message.answer(
        prompt_text,
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


async def _show_card_summary(message: Message, state: FSMContext, template: dict) -> None:
    """Показать сводку по заполненной карточке и перейти к дефектам"""
    user_id = message.from_user.id if hasattr(message, 'from_user') and message.from_user else "unknown"
    data = await state.get_data()
    filled_attributes = data.get("filled_attributes", {})
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    template_title = basic_info.get("title", "Без названия")
    
    # Формируем текст сводки
    summary_lines = [f"📋 <b>Карточка товара: {template_title}</b>\n"]
    
    if filled_attributes:
        summary_lines.append("Заполненные атрибуты:")
        for attr in product_attributes:
            attr_name = attr.get("name", "")
            if attr_name in filled_attributes:
                summary_lines.append(f"• {attr_name}: {filled_attributes[attr_name]}")
    
    # Проверяем обязательные поля
    missing_required = _check_required_fields(template, filled_attributes)
    if missing_required:
        summary_lines.append(f"\n⚠️ <b>Не заполнены обязательные поля:</b>")
        for field in missing_required:
            summary_lines.append(f"• {field}")
        summary_lines.append("\nЗаполните обязательные поля перед продолжением.")
        
        builder = InlineKeyboardBuilder()
        builder.button(text="⬅️ Назад к редактированию", callback_data="back_to_editing")
        builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
        builder.adjust(1)
        
        await state.set_state(EvaluationSetupStates.filling_card)
        await message.answer(
            "\n".join(summary_lines),
            reply_markup=builder.as_markup(),
            parse_mode=ParseMode.HTML
        )
        return
    
    # Все обязательные поля заполнены
    summary_lines.append("\n✅ Все обязательные поля заполнены.")
    await message.answer("\n".join(summary_lines), parse_mode=ParseMode.HTML)
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} заполнил все обязательные атрибуты, переходим к дефектам")
    
    # Переход к дефектам
    defect_tabs = template.get("defect_tabs", [])
    
    if defect_tabs:
        # Показываем список вкладок дефектов
        await _show_defect_tabs(message, state, template)
    else:
        # Нет дефектов - сразу к отправке
        logger.warning(f"[USER_ACTION] В шаблоне нет вкладок дефектов для пользователя {user_id}")
        await message.answer("В шаблоне нет дефектов для оценки. Переходим к отправке.")
        await _show_final_summary(message, state, template)


async def _show_defect_tabs(message: Message, state: FSMContext, template: dict) -> None:
    """Показать список вкладок дефектов для выбора"""
    user_id = message.from_user.id if hasattr(message, 'from_user') and message.from_user else "unknown"
    defect_tabs = template.get("defect_tabs", [])
    
    if not defect_tabs:
        logger.warning(f"[DEFECTS] Нет вкладок дефектов для пользователя {user_id}")
        await message.answer("В шаблоне нет дефектов для оценки.")
        await _show_final_summary(message, state, template)
        return
    
    # Сортируем вкладки по sort_order
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    logger.info(f"[DEFECTS] Показываю {len(sorted_tabs)} вкладок дефектов пользователю {user_id}")
    
    # Получаем уже заполненные вкладки
    data = await state.get_data()
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    
    # Формируем текст
    text_lines = ["📋 <b>Оценка дефектов</b>\n"]
    text_lines.append("Выберите вкладку для оценки состояния товара:\n")
    
    # Строим клавиатуру
    builder = InlineKeyboardBuilder()
    
    for tab in sorted_tabs:
        tab_id = tab.get('tab_id')
        tab_name = tab.get('tab_name', 'Без названия')
        
        # Проверяем, заполнена ли вкладка
        is_filled = tab_id in filled_defect_tabs
        button_text = f"{'✅' if is_filled else '📝'} {tab_name}"
        
        builder.button(text=button_text, callback_data=f"{DEFECT_TAB_CALLBACK_PREFIX}{tab_id}")
    
    # Кнопка завершения (показывается, если хоть одна вкладка заполнена)
    if filled_defect_tabs:
        builder.button(text="✅ Завершить оценку дефектов", callback_data="finish_defects")
    
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await state.set_state(EvaluationSetupStates.choosing_defect_tab)
    await message.answer(
        "\n".join(text_lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


async def _show_defect_criteria(message: Message, state: FSMContext, template: dict, tab: dict) -> None:
    """Показать список всех критериев из выбранной вкладки"""
    user_id = message.from_user.id if hasattr(message, 'from_user') and message.from_user else "unknown"
    tab_id = tab.get('tab_id')
    tab_name = tab.get('tab_name', 'Без названия')
    items = tab.get('items', [])
    
    logger.info(f"[DEFECTS] Показываю список критериев вкладки '{tab_name}' пользователю {user_id}, критериев: {len(items)}")
    
    if not items:
        await message.answer(f"В вкладке '{tab_name}' нет критериев для оценки.")
        await _show_defect_tabs(message, state, template)
        return
    
    # Сортируем критерии по sort_order
    sorted_items = sorted(items, key=lambda x: x.get('sort_order', 0))
    
    # Получаем уже оцененные критерии для этой вкладки
    data = await state.get_data()
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    tab_data = filled_defect_tabs.get(tab_id, {})
    
    # Находим индекс вкладки
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    tab_index = next((i for i, t in enumerate(sorted_tabs) if t.get('tab_id') == tab_id), 0)
    
    # Формируем текст
    text_lines = [f"📋 <b>{tab_name}</b>\n"]
    text_lines.append("Выберите критерий для оценки:\n")
    
    # Строим клавиатуру со всеми критериями
    builder = InlineKeyboardBuilder()
    
    for criterion_index, criterion in enumerate(sorted_items):
        criterion_id = criterion.get('item_id')
        criterion_title = criterion.get('title', 'Без названия')
        
        # Проверяем, оценен ли критерий
        is_filled = criterion_id in tab_data
        icon = "✅" if is_filled else "🔍"
        button_text = f"{icon} {criterion_title}"
        
        # Используем короткий callback: tab_index:criterion_index
        callback_data = f"{DEFECT_CRITERION_CALLBACK_PREFIX}{tab_index}:{criterion_index}"
        builder.button(text=button_text, callback_data=callback_data)
    
    # Кнопка "Добавить свой дефект"
    builder.button(text="➕ Добавить свой дефект", callback_data=ADD_CUSTOM_DEFECT_CALLBACK)
    
    # Кнопка "Назад к вкладкам"
    builder.button(text="⬅️ Назад к вкладкам", callback_data="back_to_tabs")
    
    # Если хоть один критерий оценен - показываем "Завершить вкладку"
    if tab_data:
        builder.button(text="✅ Завершить вкладку", callback_data=f"finish_tab:{tab_index}")
    
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    # Сохраняем текущую вкладку в state
    await state.update_data(
        current_defect_tab_id=tab_id,
        current_defect_tab_index=tab_index
    )
    await state.set_state(EvaluationSetupStates.viewing_criteria_list)
    
    await message.answer(
        "\n".join(text_lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


async def _show_criterion_options(message: Message, state: FSMContext, template: dict, tab: dict, criterion: dict, tab_index: int, criterion_index: int) -> None:
    """Показать варианты ответа для выбранного критерия"""
    user_id = message.from_user.id if hasattr(message, 'from_user') and message.from_user else "unknown"
    tab_id = tab.get('tab_id')
    tab_name = tab.get('tab_name', 'Без названия')
    
    criterion_title = criterion.get('title', 'Без названия')
    criterion_id = criterion.get('item_id')
    options = criterion.get('options', [])
    criterion_requires_photo = criterion.get('requires_photo', False)
    
    logger.info(f"[DEFECTS] Показываю варианты для критерия '{criterion_title}' пользователю {user_id}, опций: {len(options)}")
    
    # Формируем текст
    text_lines = [f"📋 <b>{tab_name}</b>"]
    text_lines.append(f"\n🔍 <b>{criterion_title}</b>\n")
    text_lines.append("Выберите подходящий вариант:")
    
    # Строим клавиатуру с вариантами
    builder = InlineKeyboardBuilder()
    
    for option_index, option in enumerate(options):
        label = option.get('label', 'Без названия')
        option_requires_photo = option.get('requires_photo', False)
        
        # Добавляем иконку 📷 если требуется фото
        icon = "📷 " if option_requires_photo else ""
        button_text = f"{icon}{label}"
        
        # Используем индексы: tab_index:criterion_index:option_index
        callback_data = f"{DEFECT_OPTION_CALLBACK_PREFIX}{tab_index}:{criterion_index}:{option_index}"
        
        builder.button(text=button_text, callback_data=callback_data)
    
    # Кнопка "Назад к критериям"
    builder.button(text="⬅️ Назад к критериям", callback_data=f"back_to_criteria:{tab_index}")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    # Сохраняем текущие данные в state
    await state.update_data(
        current_defect_tab_id=tab_id,
        current_defect_tab_index=tab_index,
        current_criterion_index=criterion_index,
        current_criterion_id=criterion_id,
        current_criterion_requires_photo=criterion_requires_photo
    )
    await state.set_state(EvaluationSetupStates.choosing_criterion_option)
    
    await message.answer(
        "\n".join(text_lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


def _format_effect(effect: dict) -> str:
    """Форматировать эффект для отображения"""
    effect_type = effect.get('type', 'NONE')
    value = effect.get('value', 0)
    
    if effect_type == 'REJECT':
        return "❌ ОТКАЗ"
    elif effect_type == 'PERCENT':
        return f"(-{value}%)"
    elif effect_type == 'FIXED':
        return f"(-{value} ₽)"
    elif effect_type == 'NONE':
        return ""
    else:
        return ""


async def _show_final_summary(message: Message, state: FSMContext, template: dict) -> None:
    """Показать финальную сводку перед отправкой оценщику"""
    user_id = message.from_user.id if hasattr(message, 'from_user') and message.from_user else "unknown"
    data = await state.get_data()
    filled_attributes = data.get("filled_attributes", {})
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    
    basic_info = template.get("basic_info", {})
    template_title = basic_info.get("title", "Без названия")
    
    logger.info(f"[DEFECTS] Показываю финальную сводку пользователю {user_id}")
    
    # Формируем текст сводки
    summary_lines = [f"📋 <b>Итоговая оценка: {template_title}</b>\n"]
    
    # Атрибуты
    if filled_attributes:
        summary_lines.append("✅ <b>Характеристики:</b>")
        for attr_name, attr_value in filled_attributes.items():
            summary_lines.append(f"• {attr_name}: {attr_value}")
        summary_lines.append("")
    
    # Дефекты
    if filled_defect_tabs:
        summary_lines.append("✅ <b>Оценка дефектов завершена</b>")
        summary_lines.append(f"Оценено вкладок: {len(filled_defect_tabs)}")
        summary_lines.append("")
    
    summary_lines.append("Готово к отправке оценщику.")
    
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Отправить оценщику", callback_data="send_to_evaluator")
    builder.button(text="⬅️ Изменить дефекты", callback_data="back_to_defects")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    # Устанавливаем state для финального summary
    await state.set_state(EvaluationSetupStates.filling_card)
    
    await message.answer(
        "\n".join(summary_lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


def _check_required_fields(template: dict, filled_attributes: dict) -> list[str]:
    """Проверить, все ли обязательные поля заполнены"""
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    missing = []
    
    for attr in product_attributes:
        attr_name = attr.get("name", "")
        is_required = attr.get("is_required", False)
        if is_required and (not attr_name or attr_name not in filled_attributes or not filled_attributes[attr_name]):
            missing.append(attr_name)
    
    return missing


def _append_control_buttons(builder: InlineKeyboardBuilder, *, add_back: bool) -> None:
    if add_back:
        builder.button(text="⬅️ Назад", callback_data=BACK_CALLBACK)
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)


async def _build_category_keyboard(parent_id: int | None, *, has_parent: bool) -> tuple[InlineKeyboardMarkup, list[tuple[int, str]]]:
    categories = await _list_categories(parent_id)
    builder = InlineKeyboardBuilder()
    for category_id, name in categories:
        builder.button(text=name, callback_data=f"{CATEGORY_CALLBACK_PREFIX}{category_id}")
    _append_control_buttons(builder, add_back=has_parent)
    builder.adjust(1)
    return builder.as_markup(), categories


async def _build_brand_keyboard(category_id: int) -> tuple[InlineKeyboardMarkup, list[tuple[int, str]]]:
    brands = await _list_brands_for_category(category_id)
    builder = InlineKeyboardBuilder()
    for brand_id, name in brands:
        builder.button(text=name, callback_data=f"{BRAND_CALLBACK_PREFIX}{brand_id}")
    _append_control_buttons(builder, add_back=True)
    builder.adjust(1)
    return builder.as_markup(), brands


async def _build_model_keyboard(category_id: int, brand_id: int) -> tuple[InlineKeyboardMarkup, list[tuple[int, str]]]:
    models = await _list_models_for_brand(category_id, brand_id)
    builder = InlineKeyboardBuilder()
    for model_id, name in models:
        builder.button(text=name, callback_data=f"{MODEL_CALLBACK_PREFIX}{model_id}")
    _append_control_buttons(builder, add_back=True)
    builder.adjust(1)
    return builder.as_markup(), models


def _path_to_category_path(path: list[dict]) -> str:
    """Преобразует путь из списка словарей в строку category_path"""
    if not path:
        return ""
    parts = [p.get("name", "") for p in path if p.get("name")]
    return "/".join(parts)


async def _list_templates_for_category(category_path: str) -> list[dict]:
    """Получить список шаблонов для категории из БД (все шаблоны, включая типовые)"""
    if not category_path:
        return []
    
    # Получаем все шаблоны из БД, включая типовые
    async with SessionLocal() as session:
        db_templates = await ItemTemplateLoader.list_by_category(
            session,
            category_path,
            include_typical=True  # Включаем типовые шаблоны
        )
        
        if db_templates:
            # Преобразуем ORM объекты в словари
            templates = []
            for template in db_templates:
                # Используем template_data из БД (полный JSON)
                template_dict = template.template_data if template.template_data else {}
                templates.append(template_dict)
            
            logger.info(f"[EVAL] Найдено шаблонов в БД для категории '{category_path}': {len(templates)} (включая типовые)")
            return templates
    
    # Если в БД нет, пробуем из файлов (fallback)
    logger.warning(f"[EVAL] Шаблоны для категории '{category_path}' не найдены в БД, пробую файлы")
    templates = TemplateLoader.list_templates_by_category(category_path, include_typical=True)  # Включаем типовые
    return templates


async def _build_template_keyboard(category_path: str) -> tuple[InlineKeyboardMarkup, list[dict]]:
    """Построить клавиатуру с шаблонами для категории"""
    templates = await _list_templates_for_category(category_path)
    builder = InlineKeyboardBuilder()
    
    # Добавляем кнопки для каждого шаблона
    for template in templates:
        # Получаем название из basic_info
        basic_info = template.get("basic_info", {})
        title = basic_info.get("title", "Без названия")
        
        # Обрезаем название, если слишком длинное
        if len(title) > 50:
            title = title[:47] + "..."
        
        object_id = template.get("object_id")
        if object_id:
            builder.button(text=title, callback_data=f"{TEMPLATE_CALLBACK_PREFIX}{object_id}")
    
    _append_control_buttons(builder, add_back=True)
    builder.adjust(1)
    
    return builder.as_markup(), templates


def _compose_item_label(
    category_path: list[dict],
    brand_name: str | None,
    model_name: str | None,
    custom_item_name: str | None,
) -> str:
    parts = [entry["name"] for entry in category_path if entry.get("name")]
    if brand_name and model_name:
        parts.append(f"{brand_name} {model_name}")
    else:
        if brand_name:
            parts.append(brand_name)
        if model_name:
            parts.append(model_name)
    if custom_item_name:
        parts.append(custom_item_name)
    return " / ".join(parts) if parts else "Неопределенный товар"


def _compose_lot_label(item_label: str, started_at: datetime) -> str:
    timestamp = started_at.strftime("%d.%m.%Y %H:%M")
    return f"Лот {item_label} - {timestamp}"


def _generate_lot_code(item_label: str, started_at: datetime) -> str:
    seed = f"{item_label}|{started_at.isoformat()}"
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:8].upper()
    return f"LOT-{started_at.strftime('%Y%m%d%H%M%S')}-{digest}"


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
    
    logger.info(f"[EVALUATION] _finalize_evaluation_setup вызвана. operator_id={operator_id}, data_keys={list(data.keys())}")
    
    if operator_id is None:
        logger.error(f"[EVALUATION] operator_id=None! Доступные ключи в state: {list(data.keys())}")
        await source_message.answer("Не удалось определить оператора. Начните заново командой «Начать оценку».")
        await state.clear()
        return

    category_path: list[dict] = list(data.get("category_path", []))
    category_id = category_path[-1]["id"] if category_path else None
    brand_id = data.get("selected_brand")
    brand_name = data.get("selected_brand_name")
    model_name = data.get("selected_model_name") if model_id else None
    operator_role = data.get("operator_role", "operator")

    item_label = _compose_item_label(category_path, brand_name, model_name, custom_item_name)
    started_at = datetime.now(TIMEZONE)
    lot_label = _compose_lot_label(item_label, started_at)
    lot_code = _generate_lot_code(item_label, started_at)

    async with SessionLocal() as session:
        session.expire_on_commit = False
        request = await EvaluationSessionCRUD.create_request(
            session,
            operator_id,
            lot_code=lot_code,
            lot_label=lot_label,
            category_id=category_id,
            brand_id=brand_id,
            model_id=model_id,
            custom_item_name=custom_item_name,
        )
        request_id = request.id
        evaluators = await UserCRUD.get_users_by_role(session, "evaluator")
        evaluators_data = [{"t_id": ev.t_id, "in_ban": ev.in_ban} for ev in evaluators]
        await EvaluationMessageCRUD.create_message(
            session,
            request_id,
            "system",
            source_message.from_user.id,
            "system",
            f"Создан запрос на оценку: {lot_label}. Код: {lot_code}",
        )
        
        # Сохраняем данные оценки (атрибуты + дефекты) в системное сообщение
        if filled_attributes or filled_defect_tabs:
            evaluation_details = {
                "template_data": template_data,
                "filled_attributes": filled_attributes or {},
                "filled_defect_tabs": filled_defect_tabs or {},
            }
            await EvaluationMessageCRUD.create_message(
                session,
                request_id,
                "system",
                source_message.from_user.id,
                "system",
                f"[EVALUATION_DATA] {json.dumps(evaluation_details, ensure_ascii=False)}",
            )

    await state.clear()

    await source_message.answer(
        "Запрос на оценку создан.\n"
        f"Лот: {lot_label}\n"
        f"Код для восстановления: {lot_code}\n"
        "Ждите подключения оценщика.",
    )

    if not evaluators_data:
        await source_message.answer("Пока нет подключенных оценщиков.")
        return

    role_label = "оператора" if operator_role != "admin" else "администратора"
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Принять оценку", callback_data=f"evaluation_accept_{request_id}")
    builder.adjust(1)
    accept_markup = builder.as_markup()

    # Анонимное уведомление оценщикам (без деталей лота)
    for evaluator in evaluators_data:
        if evaluator["in_ban"] or evaluator["t_id"] is None:
            continue
        try:
            await source_message.bot.send_message(
                evaluator["t_id"],
                f"🔔 <b>Новый запрос на оценку</b> от {role_label}.\n\n"
                f"Доступна новая оценка для принятия.\n"
                f"Нажмите кнопку ниже, чтобы принять и увидеть детали.",
                reply_markup=accept_markup,
                parse_mode=ParseMode.HTML,
            )
            logger.info("Отправлено анонимное уведомление оценщику %s о запросе %s", evaluator["t_id"], lot_code)
        except Exception as exc:
            logger.warning("Не удалось отправить уведомление оценщику %s: %s", evaluator["t_id"], exc)


async def _get_user_and_sessions(user_tg_id: int) -> tuple[dict | None, list[dict]]:
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, user_tg_id)
        if user is None:
            return None, []

        sessions = await EvaluationSessionCRUD.list_active_for_user(session, user)
        sessions_data: list[dict] = []
        for evaluation_session in sessions:
            if user.role in {"operator", "admin"} and evaluation_session.evaluator:
                target_tg_id = evaluation_session.evaluator.t_id
            elif user.role == "evaluator" and evaluation_session.operator:
                target_tg_id = evaluation_session.operator.t_id
            else:
                target_tg_id = None
            sessions_data.append(
                {
                    "id": evaluation_session.id,
                    "lot_label": evaluation_session.lot_label,
                    "lot_code": evaluation_session.lot_code,
                    "counterpart_tg": target_tg_id,
                    "status": evaluation_session.status,
                }
            )
        return {"role": user.role, "user_id": user.u_id}, sessions_data


def _extract_file_id(message: Message) -> str | None:
    if message.photo:
        return message.photo[-1].file_id
    if message.document:
        return message.document.file_id
    if message.video:
        return message.video.file_id
    if message.audio:
        return message.audio.file_id
    if message.voice:
        return message.voice.file_id
    if message.video_note:
        return message.video_note.file_id
    if message.sticker:
        return message.sticker.file_id
    if message.animation:
        return message.animation.file_id
    return None


def _extract_message_payload(message: Message) -> tuple[str, str | None, str | None]:
    if message.text:
        return "text", message.text, None
    if message.caption:
        file_id = _extract_file_id(message)
        message_type = message.content_type.value if message.content_type else "caption"
        return message_type, message.caption, file_id
    file_id = _extract_file_id(message)
    message_type = message.content_type.value if message.content_type else "unknown"
    return message_type, None, file_id


def _compose_payload_text(plain_text: str | None, html_text: str | None) -> str:
    if html_text:
        return html_text
    if plain_text:
        return html.escape(plain_text)
    return ""


async def _relay_message_to_counterpart(
    bot,
    *,
    session_id: int,
    counterpart_tg: int,
    sender_role: str,
    plain_text: str | None,
    html_text: str | None,
    from_chat_id: int,
    message_id: int,
) -> None:
    prefix = _role_to_label(sender_role)
    header = f"<b>Оценка №{session_id}</b>"
    if plain_text:
        payload = _compose_payload_text(plain_text, html_text)
        await bot.send_message(
            counterpart_tg,
            f"{header}\n{prefix}: {payload}",
            parse_mode=ParseMode.HTML,
        )
    else:
        await bot.send_message(
            counterpart_tg,
            f"{header}\n<b>{prefix}</b> отправил сообщение:",
            parse_mode=ParseMode.HTML,
        )
        await bot.copy_message(counterpart_tg, from_chat_id, message_id)


async def _persist_evaluation_message(
    session_id: int,
    sender_role: str,
    sender_tg_id: int,
    message_type: str,
    text: str | None,
    file_id: str | None,
) -> None:
    async with SessionLocal() as session:
        await EvaluationMessageCRUD.create_message(
            session,
            session_id,
            sender_role,
            sender_tg_id,
            message_type,
            text,
            file_id,
        )


@router.message(F.chat.type == "private", F.text.casefold() == "начать оценку")
async def start_evaluation(message: Message, state: FSMContext):
    await state.clear()

    logger.info("Пользователь %s инициирует оценку", message.from_user.id)
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        
        # Проверяем права: оператор, администратор или ID в списке администраторов
        is_allowed = False
        if user:
            is_allowed = user.role in {"operator", "admin"} or message.from_user.id in Env.ADMIN_IDS
            logger.info(f"[EVAL] Пользователь {message.from_user.id}: role={user.role}, is_allowed={is_allowed}, in_ADMIN_IDS={message.from_user.id in Env.ADMIN_IDS}")
        else:
            # Если пользователя нет в БД, проверяем только ADMIN_IDS
            is_allowed = message.from_user.id in Env.ADMIN_IDS
            logger.info(f"[EVAL] Пользователь {message.from_user.id} не найден в БД, проверяю ADMIN_IDS: {is_allowed}")
        
        if not is_allowed:
            await message.answer("Команда доступна только операторам и администраторам.")
            return

        # Если пользователь не найден в БД, но его ID в ADMIN_IDS, создаем его автоматически
        if user is None:
            if message.from_user.id in Env.ADMIN_IDS:
                # Автоматически создаем пользователя-администратора
                logger.info(f"[EVAL] Пользователь {message.from_user.id} в ADMIN_IDS, но не найден в БД - создаю автоматически")
                from bot.database.schemas import UserCreate
                
                new_user = UserCreate(
                    t_id=message.from_user.id,
                    username=message.from_user.username,
                    first_name=message.from_user.first_name or "Admin",
                    last_name=message.from_user.last_name,
                )
                # Создаем пользователя (create_user уже устанавливает роль admin для ADMIN_IDS)
                await UserCRUD.create_user(session, new_user)
                # Получаем созданного пользователя из БД
                user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
                if user is None:
                    logger.error(f"[EVAL] Не удалось создать пользователя {message.from_user.id}")
                    await message.answer("Ошибка: не удалось создать пользователя. Пожалуйста, отправьте /start")
                    return
                logger.info(f"[EVAL] Пользователь {message.from_user.id} создан с ролью {user.role}")
            else:
                logger.warning(f"[EVAL] Пользователь {message.from_user.id} не найден в БД и не в ADMIN_IDS")
                await message.answer("Ошибка: пользователь не найден в базе данных. Пожалуйста, отправьте /start")
                return
        
        operator_id = user.u_id
        operator_role = user.role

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


def _format_path_text(path: list[dict]) -> str:
    parts = [entry["name"] for entry in path if entry.get("name")]
    return " / ".join(parts) if parts else "Не выбрано"


async def _prompt_custom_name(callback: CallbackQuery, path: list[dict], brand_name: str | None) -> None:
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад", callback_data=BACK_CALLBACK)
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    path_text = _format_path_text(path + ([{"name": brand_name}] if brand_name else []))
    await callback.message.edit_text(
        (
            "Категория: {path}\n"
            "Введите сообщением название модели или краткое описание лота.\n"
            "При необходимости воспользуйтесь кнопками ниже или отправьте текст «Отмена»."
        ).format(path=path_text),
        reply_markup=builder.as_markup(),
    )
    await callback.answer()


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_category),
    F.data.startswith(CATEGORY_CALLBACK_PREFIX),
)
async def handle_category_choice(callback: CallbackQuery, state: FSMContext):
    try:
        category_id = int(callback.data[len(CATEGORY_CALLBACK_PREFIX):])
    except (ValueError, TypeError):
        await callback.answer("Категория не найдена.", show_alert=True)
        return

    category = await _fetch_category(category_id)
    if category is None:
        await callback.answer("Категория не найдена.", show_alert=True)
        return

    data = await state.get_data()
    path: list[dict] = list(data.get("category_path", []))
    path.append({"id": category_id, "name": category.name})
    await state.update_data(
        category_path=path,
        selected_category=category_id,
        selected_brand=None,
        selected_brand_name=None,
        selected_model=None,
        selected_model_name=None,
    )

    markup, subcategories = await _build_category_keyboard(category_id, has_parent=True)
    if subcategories:
        await state.set_state(EvaluationSetupStates.choosing_category)
        await callback.message.edit_text(
            "Уточните подкатегорию:",
            reply_markup=markup,
        )
        await callback.answer()
        return

    # Проверяем, есть ли шаблоны для этой категории
    category_path_str = _path_to_category_path(path)
    logger.info(f"[EVAL] Ищу шаблоны для категории: '{category_path_str}' (путь: {path})")
    
    templates = await _list_templates_for_category(category_path_str)
    logger.info(f"[EVAL] Найдено шаблонов: {len(templates)}")
    
    await state.set_state(EvaluationSetupStates.choosing_template)
    markup, templates = await _build_template_keyboard(category_path_str)
    
    # Формируем список шаблонов для отображения
    templates_text = ""
    if templates:
        templates_list = []
        for template in templates:
            basic_info = template.get("basic_info", {})
            title = basic_info.get("title", "Без названия")
            is_typical = template.get("is_typical_template", False)
            # Добавляем пометку для типовых шаблонов
            if is_typical:
                title = f"{title} (типовой)"
            templates_list.append(f"• {title}")
        templates_text = "\n".join(templates_list)
        message_text = (
            f"Категория: {_format_path_text(path)}\n\n"
            f"Шаблоны в этой категории:\n{templates_text}\n\n"
            "Выберите шаблон товара:"
        )
    else:
        message_text = (
            f"Категория: {_format_path_text(path)}\n\n"
            "Шаблонов для этой категории не найдено."
        )
    
    await callback.message.edit_text(
        message_text,
        reply_markup=markup,
    )
    
    await callback.answer()
    return


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_category),
    F.data == BACK_CALLBACK,
)
async def handle_category_back(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    path: list[dict] = list(data.get("category_path", []))
    if not path:
        await callback.answer()
        return
    path.pop()
    parent_id = path[-1]["id"] if path else None
    markup, categories = await _build_category_keyboard(parent_id, has_parent=bool(path))
    if not categories and parent_id is None:
        await callback.answer("Справочник категорий пуст.", show_alert=True)
        await state.clear()
        return
    await state.update_data(
        category_path=path,
        selected_category=path[-1]["id"] if path else None,
        selected_brand=None,
        selected_brand_name=None,
        selected_model=None,
        selected_model_name=None,
    )
    await callback.message.edit_text(
        "Выберите категорию:",
        reply_markup=markup,
    )
    await callback.answer()


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_brand),
    F.data.startswith(BRAND_CALLBACK_PREFIX),
)
async def handle_brand_choice(callback: CallbackQuery, state: FSMContext):
    try:
        brand_id = int(callback.data[len(BRAND_CALLBACK_PREFIX):])
    except (ValueError, TypeError):
        await callback.answer("Бренд не найден.", show_alert=True)
        return

    data = await state.get_data()
    category_id = data.get("selected_category")
    if category_id is None:
        await callback.answer("Сначала выберите категорию.", show_alert=True)
        return

    brands = await _list_brands_for_category(category_id)
    brand_name = next((name for bid, name in brands if bid == brand_id), None)
    if brand_name is None:
        await callback.answer("Бренд не найден.", show_alert=True)
        return

    await state.update_data(selected_brand=brand_id, selected_brand_name=brand_name)
    markup, models = await _build_model_keyboard(category_id, brand_id)
    if not models:
        await state.set_state(EvaluationSetupStates.typing_custom_name)
        data = await state.get_data()
        path = list(data.get("category_path", []))
        await _prompt_custom_name(callback, path, brand_name)
        return

    await state.set_state(EvaluationSetupStates.choosing_model)
    await callback.message.edit_text(
        "Выберите модель:",
        reply_markup=markup,
    )
    await callback.answer()


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_brand),
    F.data == BACK_CALLBACK,
)
async def handle_brand_back(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    path: list[dict] = list(data.get("category_path", []))
    if not path:
        await state.set_state(EvaluationSetupStates.choosing_category)
        markup, categories = await _build_category_keyboard(parent_id=None, has_parent=False)
        await state.update_data(category_path=[], selected_category=None)
        await callback.message.edit_text("Выберите категорию:", reply_markup=markup)
        await callback.answer()
        return
    path.pop()
    parent_id = path[-1]["id"] if path else None
    markup, categories = await _build_category_keyboard(parent_id, has_parent=bool(path))
    await state.set_state(EvaluationSetupStates.choosing_category)
    await state.update_data(
        category_path=path,
        selected_category=path[-1]["id"] if path else None,
        selected_brand=None,
        selected_brand_name=None,
        selected_model=None,
        selected_model_name=None,
    )
    await callback.message.edit_text(
        "Выберите категорию:",
        reply_markup=markup,
    )
    await callback.answer()


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_model),
    F.data.startswith(MODEL_CALLBACK_PREFIX),
)
async def handle_model_choice(callback: CallbackQuery, state: FSMContext):
    try:
        model_id = int(callback.data[len(MODEL_CALLBACK_PREFIX):])
    except (ValueError, TypeError):
        await callback.answer("Модель не найдена.", show_alert=True)
        return

    data = await state.get_data()
    category_id = data.get("selected_category")
    brand_id = data.get("selected_brand")
    if category_id is None or brand_id is None:
        await callback.answer("Не удалось определить выбранную категорию или бренд.", show_alert=True)
        return

    models = await _list_models_for_brand(category_id, brand_id)
    model_name = next((name for mid, name in models if mid == model_id), None)
    if model_name is None:
        await callback.answer("Модель не найдена.", show_alert=True)
        return

    await state.update_data(selected_model=model_id, selected_model_name=model_name)
    await callback.message.edit_text(f"Выбрана модель: {model_name}")
    await callback.answer()
    await _finalize_evaluation_setup(
        callback.message,
        state,
        model_id=model_id,
        custom_item_name=None,
    )


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_model),
    F.data == BACK_CALLBACK,
)
async def handle_model_back(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    category_id = data.get("selected_category")
    if category_id is None:
        await callback.answer("Категория не выбрана.", show_alert=True)
        return
    brand_id = data.get("selected_brand")
    markup, brands = await _build_brand_keyboard(category_id)
    if not brands:
        await callback.answer("Список брендов пуст.", show_alert=True)
        return
    await state.set_state(EvaluationSetupStates.choosing_brand)
    await state.update_data(selected_model=None, selected_model_name=None)
    await callback.message.edit_text(
        "Выберите бренд:",
        reply_markup=markup,
    )
    await callback.answer()


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_template),
    F.data.startswith(TEMPLATE_CALLBACK_PREFIX),
)
async def handle_template_choice(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора шаблона из ItemTemplate"""
    try:
        template_object_id = callback.data[len(TEMPLATE_CALLBACK_PREFIX):]
    except (ValueError, TypeError):
        await callback.answer("Шаблон не найден.", show_alert=True)
        return
    
    data = await state.get_data()
    path: list[dict] = list(data.get("category_path", []))
    category_path_str = _path_to_category_path(path)
    
    # Получаем шаблон из БД
    template = None
    async with SessionLocal() as session:
        db_template = await ItemTemplateLoader.get_by_object_id(session, template_object_id)
        if db_template and db_template.template_data:
            template = db_template.template_data
    
    # Если не найден в БД, пробуем из файлов (fallback)
    if template is None:
        logger.warning(f"[EVAL] Шаблон {template_object_id} не найден в БД, пробую файлы")
        template = TemplateLoader.get_template_by_object_id(category_path_str, template_object_id)
    
    if template is None:
        await callback.answer("Шаблон не найден.", show_alert=True)
        return
    
    # Получаем информацию о шаблоне
    basic_info = template.get("basic_info", {})
    template_title = basic_info.get("title", "Без названия")
    model = basic_info.get("model")
    brand = basic_info.get("brand")
    
    # Создаем JSON файл оценки (тип 2)
    evaluation_data = EvaluationHandler.create_evaluation_json(
        template_object_id=template_object_id,
        template_title=template_title,
        category_path=category_path_str,
        model=model,
        serial_number=None,  # Можно будет добавить позже
        defect_tabs=None  # Заполняется при выборе дефектов
    )
    
    # Сохраняем JSON файл оценки
    evaluation_file_path = EvaluationHandler.save_evaluation(evaluation_data)
    evaluation_id = evaluation_data.get("evaluation_id")
    
    if not evaluation_file_path:
        await callback.answer("Ошибка создания оценки.", show_alert=True)
        return
    
    # Сохраняем информацию о выбранном шаблоне и оценке в state
    await state.update_data(
        selected_template_object_id=template_object_id,
        selected_evaluation_id=evaluation_id,
        selected_template_title=template_title,
        evaluation_file_path=str(evaluation_file_path),
        template_data=template,
    )
    
    # Инициализируем данные карточки
    product_attributes = basic_info.get("product_attributes", [])
    filled_attributes = {}  # Словарь для хранения заполненных атрибутов
    
    await state.update_data(
        filled_attributes=filled_attributes,
        current_attribute_index=0,
    )
    
    await callback.message.edit_text(
        f"✓ Выбран шаблон: {template_title}\n\n"
        f"Оценка создана (ID: {evaluation_id})\n"
        f"Категория: {category_path_str}\n\n"
        "Начинаем заполнение карточки товара..."
    )
    await callback.answer()
    
    # Начинаем заполнение карточки
    await _start_filling_card(callback.message, state, template)


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_template),
    F.data == TEMPLATE_OTHER_CALLBACK,
)
async def handle_template_other(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора 'Другое' - используется типовой шаблон"""
    data = await state.get_data()
    path: list[dict] = list(data.get("category_path", []))
    category_path_str = _path_to_category_path(path)
    
    # Ищем типовой шаблон для категории из БД
    typical_template = None
    async with SessionLocal() as session:
        db_template = await ItemTemplateLoader.get_typical_template(session, category_path_str)
        if db_template and db_template.template_data:
            typical_template = db_template.template_data
    
    # Если не найден в БД, пробуем из файлов (fallback)
    if typical_template is None:
        logger.warning(f"[EVAL] Типовой шаблон для категории '{category_path_str}' не найден в БД, пробую файлы")
        typical_template = TemplateLoader.get_typical_template(category_path_str)
    
    if typical_template:
        # Используем типовой шаблон
        basic_info = typical_template.get("basic_info", {})
        typical_title = basic_info.get("title", "Типовой шаблон")
        template_object_id = typical_template.get("object_id")
        model = basic_info.get("model")
        
        # Создаем JSON файл оценки (тип 2) с типовым шаблоном
        evaluation_data = EvaluationHandler.create_evaluation_json(
            template_object_id=template_object_id,
            template_title=typical_title,
            category_path=category_path_str,
            model=model,
            serial_number=None,
            defect_tabs=None
        )
        
        # Сохраняем JSON файл оценки
        evaluation_file_path = EvaluationHandler.save_evaluation(evaluation_data)
        evaluation_id = evaluation_data.get("evaluation_id")
        
        await state.update_data(
            selected_template_object_id=template_object_id,
            selected_evaluation_id=evaluation_id,
            selected_template_title="Другое (типовой шаблон)",
            is_typical_template=True,
            evaluation_file_path=str(evaluation_file_path) if evaluation_file_path else None,
            template_data=typical_template,
        )
        
        await callback.message.edit_text(
            f"✓ Используется типовой шаблон для категории\n\n"
            f"Категория: {category_path_str}\n"
            f"Шаблон: {typical_title}\n"
            f"Оценка создана (ID: {evaluation_id})\n\n"
            "Введите название товара:"
        )
        await callback.answer()
        
        # Переходим к вводу названия
        await state.set_state(EvaluationSetupStates.typing_custom_name)
    else:
        # Типового шаблона нет, просто запрашиваем название
        await callback.message.edit_text(
            f"Категория: {_format_path_text(path)}\n"
            "Введите сообщением название модели или краткое описание лота.\n"
            "При необходимости воспользуйтесь кнопками ниже или отправьте текст «Отмена»."
        )
        await callback.answer()
        
        await state.set_state(EvaluationSetupStates.typing_custom_name)


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_template),
    F.data == BACK_CALLBACK,
)
async def handle_template_back(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Назад' при выборе шаблона"""
    data = await state.get_data()
    path: list[dict] = list(data.get("category_path", []))
    
    if not path:
        await state.set_state(EvaluationSetupStates.choosing_category)
        markup, categories = await _build_category_keyboard(parent_id=None, has_parent=False)
        await state.update_data(category_path=[], selected_category=None)
        await callback.message.edit_text("Выберите категорию:", reply_markup=markup)
        await callback.answer()
        return
    
    path.pop()
    parent_id = path[-1]["id"] if path else None
    markup, categories = await _build_category_keyboard(parent_id, has_parent=bool(path))
    await state.set_state(EvaluationSetupStates.choosing_category)
    await state.update_data(
        category_path=path,
        selected_category=path[-1]["id"] if path else None,
        selected_brand=None,
        selected_brand_name=None,
        selected_model=None,
        selected_model_name=None,
        selected_template_id=None,
        selected_template_object_id=None,
        selected_device_id=None,
    )
    await callback.message.edit_text(
        "Выберите категорию:",
        reply_markup=markup,
    )
    await callback.answer()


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


@router.callback_query(
    StateFilter(
        EvaluationSetupStates.filling_card,
        EvaluationSetupStates.filling_attribute,
        EvaluationSetupStates.waiting_ai_photo,
        EvaluationSetupStates.waiting_deepseek_photo,
        EvaluationSetupStates.choosing_defect_tab,
        EvaluationSetupStates.viewing_criteria_list,
        EvaluationSetupStates.choosing_criterion_option,
        EvaluationSetupStates.waiting_defect_photo,
        EvaluationSetupStates.waiting_optional_photo,
        EvaluationSetupStates.adding_custom_defect,
        EvaluationSetupStates.waiting_custom_defect_description,
        EvaluationSetupStates.waiting_custom_defect_photo,
    ),
    F.data == CANCEL_CALLBACK,
)
async def handle_filling_cancel(callback: CallbackQuery, state: FSMContext):
    """Обработчик отмены заполнения карточки с подтверждением"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) нажал кнопку отмены")
    
    # Показываем подтверждение
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да, отменить", callback_data="confirm_cancel")
    builder.button(text="❌ Нет, продолжить", callback_data="cancel_cancel")
    builder.adjust(2)
    
    try:
        await callback.message.edit_text(
            "⚠️ Вы действительно хотите отменить заполнение? Все введенные данные будут потеряны.",
            reply_markup=builder.as_markup()
        )
    except Exception:
        # Если не удалось отредактировать (например, сообщение слишком старое), отправляем новое
        await callback.message.answer(
            "⚠️ Вы действительно хотите отменить заполнение? Все введенные данные будут потеряны.",
            reply_markup=builder.as_markup()
        )
    await callback.answer()


@router.callback_query(
    StateFilter(
        EvaluationSetupStates.filling_card,
        EvaluationSetupStates.filling_attribute,
        EvaluationSetupStates.waiting_ai_photo,
        EvaluationSetupStates.waiting_deepseek_photo,
    ),
    F.data == "confirm_cancel",
)
async def handle_confirm_cancel(callback: CallbackQuery, state: FSMContext):
    """Подтверждение отмены"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) подтвердил отмену заполнения")
    
    await state.clear()
    
    try:
        await callback.message.delete()
    except Exception:
        pass
    
    await callback.bot.send_message(
        callback.from_user.id,
        "Заполнение карточки отменено. Все введенные данные удалены."
    )
    await callback.answer()


@router.callback_query(
    StateFilter(
        EvaluationSetupStates.filling_card,
        EvaluationSetupStates.filling_attribute,
        EvaluationSetupStates.waiting_ai_photo,
        EvaluationSetupStates.waiting_deepseek_photo,
    ),
    F.data == "cancel_cancel",
)
async def handle_cancel_cancel(callback: CallbackQuery, state: FSMContext):
    """Отмена отмены (продолжить заполнение)"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) отменил отмену, продолжает заполнение")
    
    data = await state.get_data()
    template = data.get("template_data")
    
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    current_state = await state.get_state()
    
    try:
        await callback.message.delete()
    except Exception:
        pass
    
    # Создаем новое сообщение для продолжения
    from aiogram.types import Message as MessageType
    from datetime import datetime
    
    new_message = MessageType(
        message_id=0,
        date=datetime.now(),
        chat=callback.message.chat if callback.message else callback.from_user,
        from_user=callback.from_user,
        content_type="text"
    )
    new_message.bot = callback.bot
    
    # Возвращаемся к списку атрибутов
    if current_state == EvaluationSetupStates.filling_attribute:
        # Если были в процессе заполнения атрибута, возвращаемся к списку
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(new_message, state, template)
    elif current_state == EvaluationSetupStates.waiting_ai_photo:
        # Если ждали фото для Perplexity, возвращаемся к списку
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(new_message, state, template)
    elif current_state == EvaluationSetupStates.waiting_deepseek_photo:
        # Если ждали фото для DeepSeek, возвращаемся к списку
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(new_message, state, template)
    else:
        # Уже в filling_card, просто показываем список
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(new_message, state, template)
    
    await callback.answer("Продолжаем заполнение")


@router.callback_query(
    StateFilter(EvaluationSetupStates.typing_custom_name),
    F.data == BACK_CALLBACK,
)
async def handle_manual_back(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    category_id = data.get("selected_category")
    brand_id = data.get("selected_brand")

    if category_id is None:
        await state.clear()
        await callback.message.edit_text("Категория не выбрана. Начните заново командой «Начать оценку».")
        await callback.answer()
        return

    if brand_id:
        markup, brands = await _build_brand_keyboard(category_id)
        if not brands:
            await callback.answer("Список брендов пуст.", show_alert=True)
            return
        await state.update_data(selected_brand=None, selected_brand_name=None)
        await state.set_state(EvaluationSetupStates.choosing_brand)
        await callback.message.edit_text("Выберите бренд:", reply_markup=markup)
        await callback.answer()
        return

    path: list[dict] = list(data.get("category_path", []))
    if path:
        path.pop()
    parent_id = path[-1]["id"] if path else None
    markup, categories = await _build_category_keyboard(parent_id, has_parent=bool(path))
    await state.set_state(EvaluationSetupStates.choosing_category)
    await state.update_data(category_path=path, selected_category=path[-1]["id"] if path else None)
    await callback.message.edit_text("Выберите категорию:", reply_markup=markup)
    await callback.answer()


@router.message(StateFilter(EvaluationSetupStates.typing_custom_name))
async def handle_manual_name_input(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text:
        await message.answer("Отправьте текстовое сообщение с названием или опишите лот.")
        return

    if text.casefold() in MANUAL_CANCEL_WORDS:
        await state.clear()
        await message.answer("Создание оценки отменено.")
        return

    # Проверяем, есть ли уже созданная оценка (при нажатии "Другое")
    data = await state.get_data()
    evaluation_id = data.get("selected_evaluation_id")
    
    if evaluation_id:
        # Обновляем название в JSON файле оценки
        evaluation_data = EvaluationHandler.load_evaluation(evaluation_id)
        if evaluation_data:
            # Обновляем название модели/товара в JSON
            device_data = evaluation_data.get("device", {})
            device_data["custom_title"] = text
            evaluation_data["device"] = device_data
            
            # Сохраняем обновленный JSON
            EvaluationHandler.save_evaluation(evaluation_data)
    
    await _finalize_evaluation_setup(
        message,
        state,
        model_id=None,
        custom_item_name=text,
    )

async def _send_evaluation_details_to_evaluator(
    bot: Bot,
    evaluator_tg: int,
    session_id: int,
    lot_label: str,
    lot_code: str,
    template_data: dict,
    filled_attributes: dict,
    filled_defect_tabs: dict,
) -> None:
    """Отправить подробную анкету с атрибутами, дефектами и фото оценщику"""
    # Формируем сообщение с атрибутами
    lines = [
        f"📋 <b>Детали оценки #{session_id}</b>\n",
        f"<b>Лот:</b> {lot_label}",
        f"<b>Код:</b> {lot_code}\n",
        "━━━━━━━━━━━━━━━━",
        "<b>📝 Атрибуты товара:</b>\n"
    ]
    
    # Добавляем атрибуты
    basic_info = template_data.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    
    for attr in product_attributes:
        attr_name = attr.get("name", "")
        attr_label = attr.get("label", attr_name)
        value = filled_attributes.get(attr_name, "Не заполнено")
        lines.append(f"• <b>{attr_label}:</b> {value}")
    
    # Добавляем информацию о дефектах
    if filled_defect_tabs:
        lines.append("\n━━━━━━━━━━━━━━━━")
        lines.append("<b>⚠️ Дефекты:</b>\n")
        
        defect_tabs = template_data.get("defect_tabs", [])
        sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
        
        for tab in sorted_tabs:
            tab_id = tab.get('tab_id')
            tab_name = tab.get('tab_name', 'Без названия')
            
            if tab_id in filled_defect_tabs:
                tab_data = filled_defect_tabs[tab_id]
                defect_details = tab_data.get("defect_details", {})
                
                if defect_details:
                    lines.append(f"\n<b>{tab_name}:</b>")
                    for criterion_id, defect_info in defect_details.items():
                        if isinstance(defect_info, dict):
                            criterion_title = defect_info.get("criterion_title", "Дефект")
                            label = defect_info.get("label", "Не указано")
                            is_custom = defect_info.get("is_custom", False)
                            icon = "✍️" if is_custom else "•"
                            lines.append(f"  {icon} <b>{criterion_title}:</b> {label}")
    
    # Отправляем текстовое сообщение
    text = "\n".join(lines)
    await bot.send_message(
        evaluator_tg,
        text,
        parse_mode=ParseMode.HTML
    )
    
    # Отправляем фото дефектов (если есть)
    photos_sent = 0
    if filled_defect_tabs:
        for tab_id, tab_data in filled_defect_tabs.items():
            defect_details = tab_data.get("defect_details", {})
            for criterion_id, defect_info in defect_details.items():
                if isinstance(defect_info, dict):
                    criterion_title = defect_info.get("criterion_title", "Дефект")
                    label = defect_info.get("label", "")
                    
                    # Поддерживаем как старый формат (photo_url), так и новый (photo_urls)
                    photo_urls = defect_info.get("photo_urls", [])
                    old_photo_url = defect_info.get("photo_url")
                    
                    # Если старый формат, преобразуем в новый
                    if old_photo_url and not photo_urls:
                        photo_urls = [old_photo_url]
                    
                    # Отправляем все фото
                    if photo_urls:
                        for idx, photo_url in enumerate(photo_urls, 1):
                            try:
                                # Добавляем номер фото если их больше одной
                                if len(photo_urls) > 1:
                                    caption = f"📷 <b>{criterion_title}</b> (фото {idx}/{len(photo_urls)})\n{label}"
                                else:
                                    caption = f"📷 <b>{criterion_title}</b>\n{label}"
                                
                                await bot.send_photo(
                                    evaluator_tg,
                                    photo_url,
                                    caption=caption,
                                    parse_mode=ParseMode.HTML
                                )
                                photos_sent += 1
                            except Exception as e:
                                logger.error(f"[EVALUATION] Ошибка отправки фото дефекта оценщику {evaluator_tg}: {e}")
        
        if photos_sent > 0:
            logger.info(f"[EVALUATION] Отправлено {photos_sent} фото дефектов оценщику {evaluator_tg}")
    
    # Подсчитываем количество дефектов для оценки
    defects_count = 0
    if filled_defect_tabs:
        for tab_data in filled_defect_tabs.values():
            defect_details = tab_data.get("defect_details", {})
            defects_count += len([d for d in defect_details.values() if isinstance(d, dict)])
    
    # Добавляем кнопку "Начать оценку"
    builder = InlineKeyboardBuilder()
    builder.button(text="💰 Начать оценку", callback_data=f"{START_ASSESSMENT_CALLBACK}:{session_id}")
    builder.adjust(1)
    
    await bot.send_message(
        evaluator_tg,
        f"━━━━━━━━━━━━━━━━\n\n"
        f"📊 <b>Готовы начать оценку?</b>\n\n"
        f"Дефектов для оценки: <b>{defects_count} шт.</b>\n\n"
        f"Нажмите кнопку ниже:",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.callback_query(F.data.startswith("evaluation_accept_"))
async def accept_evaluation(callback: CallbackQuery):
    try:
        request_id = int(callback.data.split("_")[-1])
    except (ValueError, IndexError):
        await callback.answer("Некорректный запрос.", show_alert=True)
        return

    async with SessionLocal() as session:
        evaluator = await UserCRUD.fetch_user_by_tg_id(session, callback.from_user.id)
        if evaluator is None or evaluator.role != "evaluator":
            await callback.answer("Только оценщики могут принимать запросы.", show_alert=True)
            return
        request = await EvaluationSessionCRUD.get_request_by_id(session, request_id)
        if request is None:
            await callback.answer("Запрос не найден или истёк.", show_alert=True)
            return
        if request.status == EvaluationSessionCRUD.STATUS_ACTIVE:
            await callback.answer("Запрос уже принят другим оценщиком.", show_alert=True)
            return
        if request.status == EvaluationSessionCRUD.STATUS_CLOSED:
            await callback.answer("Запрос уже закрыт.", show_alert=True)
            return
        updated_request = await EvaluationSessionCRUD.assign_evaluator(session, request, evaluator.u_id)
        session_id = updated_request.id
        operator_tg = updated_request.operator.t_id if updated_request.operator else None
        lot_label = updated_request.lot_label
        lot_code = updated_request.lot_code
        await EvaluationMessageCRUD.create_message(
            session,
            session_id,
            "evaluator",
            callback.from_user.id,
            "system",
            "Оценщик принял запрос",
        )
        
        # Загружаем данные оценки из системных сообщений
        messages = await EvaluationMessageCRUD.get_messages_by_session(session, session_id)
        evaluation_details = None
        for msg in messages:
            if msg.text and msg.text.startswith("[EVALUATION_DATA]"):
                try:
                    json_str = msg.text[len("[EVALUATION_DATA] "):]
                    evaluation_details = json.loads(json_str)
                    break
                except Exception as e:
                    logger.error(f"[EVALUATION] Ошибка парсинга данных оценки: {e}")
    
    await callback.answer("Вы приняли оценку.")
    
    # Отправляем уведомление о начале оценки
    await _notify_evaluation_started(
        callback.bot,
        lot_label=lot_label,
        lot_code=lot_code,
        operator_tg=operator_tg,
        evaluator_tg=callback.from_user.id,
        initiator_tg=callback.from_user.id,
    )
    
    # Отправляем подробную анкету оценщику
    if evaluation_details:
        await _send_evaluation_details_to_evaluator(
            callback.bot,
            callback.from_user.id,
            session_id,
            lot_label,
            lot_code,
            evaluation_details.get("template_data", {}),
            evaluation_details.get("filled_attributes", {}),
            evaluation_details.get("filled_defect_tabs", {}),
        )
    else:
        logger.warning(f"[EVALUATION] Не найдены данные оценки для session_id={session_id}")


@router.callback_query(F.data.startswith(START_ASSESSMENT_CALLBACK))
async def handle_start_assessment(callback: CallbackQuery, state: FSMContext):
    """Обработчик начала оценки дефектов оценщиком"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} начал оценку для session_id={session_id}")
    
    async with SessionLocal() as session:
        # Загружаем данные оценки из системных сообщений
        messages = await EvaluationMessageCRUD.get_messages_by_session(session, session_id)
        evaluation_details = None
        for msg in messages:
            if msg.text and msg.text.startswith("[EVALUATION_DATA]"):
                try:
                    json_str = msg.text[len("[EVALUATION_DATA] "):]
                    evaluation_details = json.loads(json_str)
                    break
                except Exception as e:
                    logger.error(f"[EVALUATOR_ASSESSMENT] Ошибка парсинга данных оценки: {e}")
        
        if not evaluation_details:
            await callback.answer("Ошибка: данные оценки не найдены.", show_alert=True)
            return
        
        # Сохраняем данные в state
        await state.update_data(
            session_id=session_id,
            evaluation_details=evaluation_details,
            defect_assessments={},  # {defect_key: {"deduction": amount, "comment": text, "photo_ids": []}}
        )
    
    await callback.answer()
    
    # Запрашиваем базовую цену
    await state.set_state(EvaluatorAssessmentStates.waiting_base_price)
    
    # Получаем подсказки по последним ценам
    template_data = evaluation_details.get("template_data", {})
    template_object_id = template_data.get("basic_info", {}).get("object_id")
    category_path = template_data.get("basic_info", {}).get("category_path", "")
    
    logger.info(f"[EVALUATOR_HINTS] Запрос подсказок по ценам: template_object_id={template_object_id}, category_path={category_path}")
    
    price_hints_text = ""
    if template_object_id:
        try:
            async with SessionLocal() as db_session:
                hints = await ItemEvaluationCRUD.get_recent_prices_hints(
                    db_session,
                    template_object_id,
                    category_path,
                    limit=3
                )
                
                logger.info(f"[EVALUATOR_HINTS] Получено подсказок: total={hints['total_count']}, exact={len(hints['exact_matches'])}, similar={len(hints['similar_matches'])}")
                
                if hints['total_count'] > 0:
                    total = hints['total_count']
                    price_hints_text = f"\n\n💡 <b>Последние оценки ({total} шт.):</b>\n"
                    
                    # Показываем точные совпадения
                    all_prices = []
                    for hint in hints['exact_matches']:
                        date_str = _format_datetime(hint['date'])
                        status_marker = " ❌" if hint.get('status') != 'completed' else ""
                        
                        title = hint['title']
                        if len(title) > 25:
                            title = title[:22] + "..."
                        
                        all_prices.append(f"{hint['final_price']:.0f}")
                        price_hints_text += (
                            f"• <code>{hint['final_price']:.0f} ₽</code> - {title} ({date_str[:10]}){status_marker}\n"
                        )
                    
                    # Показываем похожие
                    for hint in hints['similar_matches']:
                        date_str = _format_datetime(hint['date'])
                        status_marker = " ❌" if hint.get('status') != 'completed' else ""
                        
                        title = hint['title']
                        if len(title) > 25:
                            title = title[:22] + "..."
                        
                        all_prices.append(f"{hint['final_price']:.0f}")
                        price_hints_text += (
                            f"• <code>{hint['final_price']:.0f} ₽</code> - {title} ({date_str[:10]}) ⚠️{status_marker}\n"
                        )
                    
                    if all_prices:
                        price_hints_text += f"\n🔢 <b>Последние 3:</b> {', '.join(all_prices)}\n"
        except Exception as e:
            logger.error(f"[EVALUATOR_HINTS] Ошибка получения подсказок по ценам: {e}")
    
    builder = InlineKeyboardBuilder()
    builder.button(text="💬 Включить чат с оператором", callback_data=f"{ENABLE_CHAT_CALLBACK}:{session_id}")
    builder.adjust(1)
    
    await callback.message.answer(
        f"💰 <b>Шаг 1: Базовая цена</b>\n\n"
        f"Укажите цену товара в идеальном состоянии (в рублях):"
        f"{price_hints_text}",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.message(
    StateFilter(EvaluatorAssessmentStates.waiting_base_price),
    F.content_type == "text",
)
async def handle_base_price(message: Message, state: FSMContext):
    """Обработчик ввода базовой цены"""
    user_id = message.from_user.id
    
    try:
        base_price = float(message.text.strip().replace(",", ".").replace(" ", ""))
        if base_price <= 0:
            raise ValueError("Цена должна быть положительной")
    except ValueError:
        await message.answer(
            "❌ Пожалуйста, введите корректную цену (число больше 0).\n\n"
            "Например: <code>50000</code>",
            parse_mode=ParseMode.HTML
        )
        return
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} указал базовую цену: {base_price}")
    
    # Сохраняем базовую цену
    await state.update_data(base_price=base_price)
    
    # Переходим к оценке дефектов
    await _start_defect_assessment(message, state)


async def _start_defect_assessment(message: Message, state: FSMContext):
    """Начать оценку дефектов"""
    data = await state.get_data()
    base_price = data.get("base_price", 0)
    evaluation_details = data.get("evaluation_details", {})
    filled_defect_tabs = evaluation_details.get("filled_defect_tabs", {})
    template_data = evaluation_details.get("template_data", {})
    
    # Собираем все дефекты для оценки
    defects_to_assess = []
    
    defect_tabs = template_data.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    for tab in sorted_tabs:
        tab_id = tab.get('tab_id')
        tab_name = tab.get('tab_name', 'Без названия')
        
        if tab_id in filled_defect_tabs:
            tab_data = filled_defect_tabs[tab_id]
            defect_details = tab_data.get("defect_details", {})
            
            for criterion_id, defect_info in defect_details.items():
                if isinstance(defect_info, dict):
                    defects_to_assess.append({
                        "tab_id": tab_id,
                        "tab_name": tab_name,
                        "criterion_id": criterion_id,
                        "criterion_title": defect_info.get("criterion_title", "Дефект"),
                        "label": defect_info.get("label", ""),
                        "is_custom": defect_info.get("is_custom", False),
                        "selected_option_id": defect_info.get("selected_option_id", ""),
                    })
    
    # Получаем подсказки по дефектам
    defect_hints = {}
    template_object_id = template_data.get("basic_info", {}).get("object_id")
    category_path = template_data.get("basic_info", {}).get("category_path", "")
    
    if template_object_id and defects_to_assess:
        try:
            # Формируем список дефектов в формате для запроса
            defect_tabs_for_hints = []
            for defect in defects_to_assess:
                tab_id = defect.get("tab_id")
                # Проверяем, есть ли уже вкладка с таким tab_id
                existing_tab = next((t for t in defect_tabs_for_hints if t.get('tab_id') == tab_id), None)
                if not existing_tab:
                    defect_tabs_for_hints.append({
                        'tab_id': tab_id,
                        'items': []
                    })
                    existing_tab = defect_tabs_for_hints[-1]
                
                # Добавляем дефект в items
                existing_tab['items'].append({
                    'item_id': defect.get("criterion_id"),
                    'selected_option_id': defect.get("selected_option_id", "")
                })
            
            async with SessionLocal() as db_session:
                defect_hints = await ItemEvaluationCRUD.get_defect_price_adjustments_hints(
                    db_session,
                    template_object_id,
                    category_path,
                    defect_tabs_for_hints,
                    limit=3
                )
                logger.info(f"[EVALUATOR_HINTS] Получено подсказок по дефектам: {len(defect_hints)}")
        except Exception as e:
            logger.error(f"[EVALUATOR_HINTS] Ошибка получения подсказок по дефектам: {e}")
    
    # Благодарим за базовую цену
    await message.answer(
        f"✅ <b>Базовая цена:</b> {base_price:,.0f} ₽",
        parse_mode=ParseMode.HTML
    )
    
    if not defects_to_assess:
        # Нет дефектов - показываем итог
        await _show_assessment_summary(message, state)
        return
    
    # Сохраняем список дефектов и текущий индекс
    await state.update_data(
        defects_to_assess=defects_to_assess,
        current_defect_index=0,
        defect_hints=defect_hints,
    )
    
    # Показываем первый дефект для оценки
    await _show_defect_for_assessment(message, state, defects_to_assess[0], 0, len(defects_to_assess))


async def _show_defect_for_assessment(message: Message, state: FSMContext, defect: dict, index: int, total: int):
    """Показать дефект для оценки"""
    user_id = message.from_user.id if hasattr(message, 'from_user') and message.from_user else "unknown"
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Показываю дефект {index + 1}/{total} для оценки пользователю {user_id}")
    
    tab_name = defect.get("tab_name", "")
    criterion_title = defect.get("criterion_title", "")
    label = defect.get("label", "")
    is_custom = defect.get("is_custom", False)
    
    icon = "✍️" if is_custom else "⚠️"
    
    text = (
        f"⚠️ <b>Оценка дефекта {index + 1}/{total}</b>\n\n"
        f"📂 <b>Категория:</b> {tab_name}\n"
        f"{icon} <b>Дефект:</b> {criterion_title}\n"
        f"<b>Состояние:</b> {label}\n\n"
        f"━━━━━━━━━━━━━━━━\n\n"
        f"💰 Укажите вычет в рублях (0 - без вычета):"
    )
    
    # Добавляем подсказки по дефекту
    data = await state.get_data()
    defect_hints = data.get("defect_hints", {})
    defect_key = f"{defect['tab_id']}:{defect['criterion_id']}"
    
    if defect_key in defect_hints:
        hints = defect_hints[defect_key]
        if hints:
            text += f"\n\n💡 <b>Предыдущие оценки ({len(hints)} шт.):</b>\n"
            
            all_adjustments = []
            for hint in hints:
                date_str = _format_datetime(hint['date'])
                adjustment = hint['adjustment']
                model_marker = " ⚠️" if not hint['is_exact'] else ""
                status_marker = " ❌" if hint.get('status') != 'completed' else ""
                
                # Укорачиваем название модели если нужно
                title = hint['title']
                if len(title) > 30:
                    title = title[:27] + "..."
                
                all_adjustments.append(f"{adjustment:.0f}")
                text += f"• <code>{adjustment:.0f} ₽</code> - {title} ({date_str[:10]}){model_marker}{status_marker}\n"
            
            if all_adjustments:
                text += f"\n🔢 <b>Последние 3:</b> {', '.join(all_adjustments)}\n"
    
    # Создаем уникальный ключ для дефекта
    defect_key = f"{defect['tab_id']}:{defect['criterion_id']}"
    await state.update_data(current_defect_key=defect_key)
    
    data = await state.get_data()
    session_id = data.get("session_id")
    
    builder = InlineKeyboardBuilder()
    builder.button(text="💬 Включить чат", callback_data=f"enable_chat")
    builder.adjust(1)
    
    await state.set_state(EvaluatorAssessmentStates.waiting_defect_deduction)
    
    await message.answer(
        text,
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.message(
    StateFilter(EvaluatorAssessmentStates.waiting_defect_deduction),
    F.content_type == "text",
)
async def handle_defect_deduction(message: Message, state: FSMContext):
    """Обработчик ввода вычета за дефект"""
    user_id = message.from_user.id
    
    try:
        deduction = float(message.text.strip().replace(",", ".").replace(" ", ""))
        if deduction < 0:
            raise ValueError("Вычет не может быть отрицательным")
    except ValueError:
        await message.answer(
            "❌ Пожалуйста, введите корректное число (0 или больше).",
            parse_mode=ParseMode.HTML
        )
        return
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} указал вычет: {deduction}")
    
    # Сохраняем вычет
    data = await state.get_data()
    defect_key = data.get("current_defect_key")
    defect_assessments = data.get("defect_assessments", {})
    base_price = data.get("base_price", 0)
    
    if defect_key not in defect_assessments:
        defect_assessments[defect_key] = {}
    
    defect_assessments[defect_key]["deduction"] = deduction
    await state.update_data(defect_assessments=defect_assessments)
    
    # Проверяем, не будет ли цена отрицательной
    total_deduction = sum(a.get("deduction", 0) for a in defect_assessments.values())
    final_price = base_price - total_deduction
    
    warning = ""
    if final_price <= 0:
        warning = f"\n\n⚠️ <b>Внимание!</b> Итоговая цена: <b>{final_price:,.0f} ₽</b> (отрицательная или ноль)"
    
    # Предлагаем добавить комментарий и/или фото
    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Добавить комментарий", callback_data="add_comment")
    builder.button(text="📷 Добавить фото", callback_data="add_photo")
    builder.button(text="⏭️ Пропустить", callback_data="skip_extras")
    builder.adjust(1)
    
    await state.set_state(EvaluatorAssessmentStates.waiting_defect_comment)
    
    await message.answer(
        f"✅ Вычет сохранен: <b>{deduction:,.0f} ₽</b>{warning}\n\n"
        f"Хотите добавить дополнительную информацию?",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.message(
    StateFilter(EvaluatorAssessmentStates.waiting_defect_comment),
    F.content_type == "text",
)
async def handle_defect_comment(message: Message, state: FSMContext):
    """Обработчик комментария к дефекту"""
    user_id = message.from_user.id
    comment = message.text.strip()
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} добавил комментарий: {comment[:50]}...")
    
    # Сохраняем комментарий
    data = await state.get_data()
    defect_key = data.get("current_defect_key")
    defect_assessments = data.get("defect_assessments", {})
    
    if defect_key in defect_assessments:
        defect_assessments[defect_key]["comment"] = comment
        await state.update_data(defect_assessments=defect_assessments)
    
    await message.answer("✅ Комментарий сохранен!")
    
    # Предлагаем добавить фото
    builder = InlineKeyboardBuilder()
    builder.button(text="📷 Добавить фото", callback_data="add_photo")
    builder.button(text="⏭️ Пропустить", callback_data="skip_extras")
    builder.adjust(1)
    
    await message.answer(
        "Хотите добавить фото?",
        reply_markup=builder.as_markup()
    )


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.waiting_defect_comment),
    F.data == "add_comment",
)
async def handle_add_comment_button(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Добавить комментарий'"""
    await callback.answer()
    
    builder = InlineKeyboardBuilder()
    builder.button(text="⏭️ Пропустить", callback_data="skip_extras")
    builder.adjust(1)
    
    await callback.message.answer(
        "📝 Отправьте текст комментария:",
        reply_markup=builder.as_markup()
    )


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.waiting_defect_comment),
    F.data == "add_photo",
)
async def handle_add_photo_button(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Добавить фото'"""
    await callback.answer()
    await state.set_state(EvaluatorAssessmentStates.waiting_evaluator_photo)
    
    builder = InlineKeyboardBuilder()
    builder.button(text="⏭️ Пропустить", callback_data=SKIP_DEFECT_PHOTO_CALLBACK)
    builder.adjust(1)
    
    await callback.message.answer(
        "📷 Отправьте фото дефекта:",
        reply_markup=builder.as_markup()
    )


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.waiting_defect_comment),
    F.data == "skip_extras",
)
async def handle_skip_extras(callback: CallbackQuery, state: FSMContext):
    """Обработчик пропуска комментария и фото"""
    await callback.answer()
    await _move_to_next_defect(callback.message, state)




@router.message(
    StateFilter(EvaluatorAssessmentStates.waiting_evaluator_photo),
    F.content_type == "photo",
)
async def handle_evaluator_photo(message: Message, state: FSMContext):
    """Обработчик фото от оценщика"""
    user_id = message.from_user.id
    photo = message.photo[-1]
    file_id = photo.file_id
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} добавил фото (file_id={file_id})")
    
    # Сохраняем file_id фото
    data = await state.get_data()
    defect_key = data.get("current_defect_key")
    defect_assessments = data.get("defect_assessments", {})
    
    if defect_key in defect_assessments:
        if "photo_ids" not in defect_assessments[defect_key]:
            defect_assessments[defect_key]["photo_ids"] = []
        defect_assessments[defect_key]["photo_ids"].append(file_id)
        await state.update_data(defect_assessments=defect_assessments)
    
    await message.answer("✅ Фото сохранено!")
    
    # Переходим к следующему дефекту
    await _move_to_next_defect(message, state)


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.waiting_evaluator_photo),
    F.data == SKIP_DEFECT_PHOTO_CALLBACK,
)
async def handle_skip_evaluator_photo(callback: CallbackQuery, state: FSMContext):
    """Обработчик пропуска фото"""
    await callback.answer()
    await _move_to_next_defect(callback.message, state)


async def _move_to_next_defect(message: Message, state: FSMContext):
    """Перейти к следующему дефекту или показать итог"""
    data = await state.get_data()
    defects_to_assess = data.get("defects_to_assess", [])
    current_index = data.get("current_defect_index", 0)
    
    next_index = current_index + 1
    
    data = await state.get_data()
    is_editing = data.get("is_editing_defect", False)
    is_additional = data.get("is_additional_assessment", False)
    
    if next_index < len(defects_to_assess):
        # Есть еще дефекты
        await state.update_data(current_defect_index=next_index, is_editing_defect=False)
        await _show_defect_for_assessment(message, state, defects_to_assess[next_index], next_index, len(defects_to_assess))
    else:
        # Все дефекты оценены
        if is_editing or is_additional:
            # Возвращаемся в меню редактирования
            await state.update_data(is_editing_defect=False)
            await _show_evaluation_edit_menu(message, state)
        else:
            # Показываем итоговую сводку (первая оценка)
            await _show_assessment_summary(message, state)


async def _show_assessment_summary(message: Message, state: FSMContext):
    """Показать итоговую сводку оценки"""
    data = await state.get_data()
    base_price = data.get("base_price", 0)
    defect_assessments = data.get("defect_assessments", {})
    defects_to_assess = data.get("defects_to_assess", [])
    
    # Подсчитываем итоговый вычет
    total_deduction = sum(
        assessment.get("deduction", 0)
        for assessment in defect_assessments.values()
    )
    
    final_price = base_price - total_deduction
    
    # Формируем сводку
    lines = [
        "📊 <b>Итоговая оценка</b>\n",
        f"💰 Базовая цена: <b>{base_price:,.0f} ₽</b>",
        f"⚠️ Всего дефектов: <b>{len(defects_to_assess)}</b>",
        f"📉 Общий вычет: <b>{total_deduction:,.0f} ₽</b>\n",
        "━━━━━━━━━━━━━━━━",
        f"✅ <b>Итоговая цена: {final_price:,.0f} ₽</b>",
    ]
    
    if defect_assessments:
        lines.append("\n<b>Детали по дефектам:</b>\n")
        for defect in defects_to_assess:
            defect_key = f"{defect['tab_id']}:{defect['criterion_id']}"
            if defect_key in defect_assessments:
                assessment = defect_assessments[defect_key]
                deduction = assessment.get("deduction", 0)
                comment = assessment.get("comment", "")
                has_photos = len(assessment.get("photo_ids", [])) > 0
                
                photo_icon = "📷 " if has_photos else ""
                lines.append(
                    f"• {defect['criterion_title']}: {defect['label']}\n"
                    f"  Вычет: <b>{deduction:,.0f} ₽</b> {photo_icon}"
                )
                if comment:
                    lines.append(f"  💬 {comment}")
    
    builder = InlineKeyboardBuilder()
    session_id = data.get("session_id")
    is_additional = data.get("is_additional_assessment", False)
    
    if is_additional:
        builder.button(text="✅ Отправить дооценку оператору", callback_data="send_additional_assessment")
    else:
        builder.button(text="✅ Отправить результат оператору", callback_data="send_assessment")
    
    builder.button(text="💬 Включить чат", callback_data="enable_chat")
    builder.adjust(1)
    
    await state.set_state(EvaluatorAssessmentStates.assessing_defects)
    
    await message.answer(
        "\n".join(lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценка завершена. Базовая цена: {base_price}, итоговая: {final_price}, is_additional: {is_additional}")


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
        if meta:
            await _notify_evaluation_finished(
                message.bot,
                lot_label=meta["lot_label"],
                lot_code=meta["lot_code"],
                session_id=meta["session_id"],
                operator_tg=meta["operator_tg"],
                evaluator_tg=meta["evaluator_tg"],
                initiator_tg=meta["initiator_tg"],
            )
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


@router.callback_query(F.data.startswith(FINISH_CALLBACK_PREFIX))
async def finish_evaluation_callback(callback: CallbackQuery):
    try:
        session_id = int(callback.data[len(FINISH_CALLBACK_PREFIX):])
    except (ValueError, TypeError):
        await callback.answer("Некорректный номер оценки.", show_alert=True)
        return

    success, actor_text, markup, meta = await _close_session_for_user(session_id, callback.from_user.id)
    if not success:
        await callback.answer(actor_text, show_alert=True)
        return

    try:
        if callback.message:
            await callback.message.edit_text(actor_text, reply_markup=markup)
        else:
            await callback.bot.send_message(callback.from_user.id, actor_text, reply_markup=markup)
    except Exception:
        await callback.bot.send_message(callback.from_user.id, actor_text, reply_markup=markup)
    await callback.answer("Оценка завершена.")

    if meta:
        await _notify_evaluation_finished(
            callback.bot,
            lot_label=meta["lot_label"],
            lot_code=meta["lot_code"],
            session_id=meta["session_id"],
            operator_tg=meta["operator_tg"],
            evaluator_tg=meta["evaluator_tg"],
            initiator_tg=meta["initiator_tg"],
        )


@router.callback_query(F.data.startswith(RESTORE_CALLBACK_PREFIX))
async def restore_evaluation_callback(callback: CallbackQuery):
    try:
        session_id = int(callback.data[len(RESTORE_CALLBACK_PREFIX):])
    except (ValueError, TypeError):
        await callback.answer("Некорректный номер оценки.", show_alert=True)
        return

    prompt_markup: InlineKeyboardMarkup | None = None
    notified = False
    initiator_role: str | None = None
    lot_label = ""
    lot_code = ""

    try:
        async with SessionLocal() as session:
            session.expire_on_commit = False
            user = await UserCRUD.fetch_user_by_tg_id(session, callback.from_user.id)
            if user is None or user.role not in {"operator", "evaluator", "admin"}:
                await callback.answer("Команда доступна только участникам оценки.", show_alert=True)
                return

            session_record = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
            if session_record:
                operator = session_record.operator
                if operator is None and session_record.operator_id is not None:
                    operator = await session_record.awaitable_attrs.operator
                evaluator = session_record.evaluator
                if evaluator is None and session_record.evaluator_id is not None:
                    evaluator = await session_record.awaitable_attrs.evaluator
            else:
                operator = None
                evaluator = None
            validation_error = await _validate_restore(session, user, session_record)
            if validation_error:
                await callback.answer(validation_error, show_alert=True)
                return

            lot_label = session_record.lot_label
            lot_code = session_record.lot_code
            initiator_role = user.role
            operator_tg = operator.t_id if operator else None
            evaluator_tg = evaluator.t_id if evaluator else None
            logger.info(
                f"Restore request: lot={lot_code} initiator={callback.from_user.id} role={initiator_role}"
            )

            await EvaluationMessageCRUD.create_message(
                session,
                session_record.id,
                "system",
                callback.from_user.id,
                "system",
                f"{user.role} запросил восстановление оценки",
            )

            prompt_markup, notified = await _send_restore_prompt(
                callback.bot,
                session_id,
                lot_label,
                lot_code,
                initiator_role=initiator_role,
                initiator_tg=callback.from_user.id,
                operator_tg=operator_tg,
                evaluator_tg=evaluator_tg,
            )
            counterpart_tg = evaluator_tg if initiator_role in {"operator", "admin"} else operator_tg
            if notified:
                logger.info(
                    f"Restore counterpart notified: lot={lot_code} initiator={callback.from_user.id} counterpart={counterpart_tg}"
                )
            else:
                logger.info(
                    f"Restore counterpart unavailable: lot={lot_code} initiator={callback.from_user.id} counterpart={counterpart_tg}"
                )
    except Exception as exc:  # pragma: no cover - диагностическое логирование
        logger.exception(f"Restore evaluation callback failed: {exc}")
        await callback.answer("Во время восстановления произошла ошибка. Сообщите администратору.", show_alert=True)
        return

    if initiator_role is None:
        await callback.answer("Не удалось подготовить восстановление.", show_alert=True)
        return

    if callback.message:
        try:
            await callback.message.edit_text(
                _format_restore_prompt_initiator(lot_label, lot_code, initiator_role, notified),
                reply_markup=prompt_markup,
            )
        except Exception:
            await callback.message.answer(
                _format_restore_prompt_initiator(lot_label, lot_code, initiator_role, notified),
                reply_markup=prompt_markup,
            )
    else:
        await callback.bot.send_message(
            callback.from_user.id,
            _format_restore_prompt_initiator(lot_label, lot_code, initiator_role, notified),
            reply_markup=prompt_markup,
        )

    if notified:
        await callback.answer("Запрос на восстановление отправлен.")
    else:
        await callback.answer("Не удалось отправить запрос второй стороне. Проверьте участников.", show_alert=True)


@router.callback_query(F.data.regexp(r"^evaluation_restore_\d+$"))
async def restore_evaluation_callback_legacy(callback: CallbackQuery):
    try:
        session_id = int(callback.data.split("_")[-1])
    except (ValueError, TypeError):
        await callback.answer("Некорректный номер оценки.", show_alert=True)
        return

    await restore_evaluation_callback(callback)


@router.callback_query(F.data.startswith(RESTORE_CONFIRM_CALLBACK_PREFIX))
async def confirm_restore_callback(callback: CallbackQuery):
    token = callback.data[len(RESTORE_CONFIRM_CALLBACK_PREFIX):]
    try:
        session_part, initiator_part = token.split(":")
        session_id = int(session_part)
        initiator_tg = int(initiator_part)
    except (ValueError, TypeError):
        await callback.answer("Некорректный номер оценки.", show_alert=True)
        return

    if callback.from_user.id == initiator_tg:
        await callback.answer("Нужно дождаться подтверждения второй стороны.", show_alert=True)
        return

    success, actor_text, actor_markup, meta = await _reopen_session(session_id, callback.from_user.id)
    if not success:
        await callback.answer(actor_text or "Не удалось восстановить оценку.", show_alert=True)
        return

    await callback.answer("Оценка активирована.")
    if callback.message:
        try:
            await callback.message.edit_text(actor_text, reply_markup=actor_markup)
        except Exception:
            await callback.message.answer(actor_text, reply_markup=actor_markup)
    else:
        await callback.bot.send_message(callback.from_user.id, actor_text, reply_markup=actor_markup)

    if meta:
        logger.info(
            f"Restore accepted: lot={meta['lot_code']} acceptor={callback.from_user.id} role={meta.get('actor_role')}"
        )
        await _notify_evaluation_started(
            callback.bot,
            lot_label=meta["lot_label"],
            lot_code=meta["lot_code"],
            operator_tg=meta.get("operator_tg"),
            evaluator_tg=meta.get("evaluator_tg"),
            initiator_tg=callback.from_user.id,
        )


@router.message(F.chat.type == "private", F.text.regexp(r"(?i)^восстановить\s+оценку\s+[A-Za-z0-9\-]+$"))
async def restore_evaluation_command(message: Message):
    text = message.text or ""
    match = RESTORE_COMMAND_PATTERN.match(text)
    if not match:
        await message.answer("Не удалось распознать код оценки.")
        return
    lot_token = match.group(1)

    async with SessionLocal() as session:
        session.expire_on_commit = False
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        if user is None or user.role not in {"operator", "evaluator", "admin"}:
            await message.answer("Команда доступна только участникам оценки.")
            return

        if lot_token.isdigit():
            session_record = await EvaluationSessionCRUD.get_request_by_id(session, int(lot_token))
        else:
            session_record = await EvaluationSessionCRUD.get_request_by_lot_code(session, lot_token)

        validation_error = await _validate_restore(session, user, session_record)
        if validation_error:
            await message.answer(validation_error)
            return

        lot_label = session_record.lot_label
        lot_code = session_record.lot_code
        session_id = session_record.id
        initiator_role = user.role
        operator = session_record.operator
        if operator is None and session_record.operator_id is not None:
            operator = await session_record.awaitable_attrs.operator
        evaluator = session_record.evaluator
        if evaluator is None and session_record.evaluator_id is not None:
            evaluator = await session_record.awaitable_attrs.evaluator
        operator_tg = operator.t_id if operator else None
        evaluator_tg = evaluator.t_id if evaluator else None
        logger.info(
            f"Restore request (command): lot={lot_code} initiator={message.from_user.id} role={initiator_role}"
        )
        await EvaluationMessageCRUD.create_message(
            session,
            session_id,
            "system",
            message.from_user.id,
            "system",
            f"{user.role} запросил восстановление оценки",
        )
        prompt_markup, notified = await _send_restore_prompt(
            message.bot,
            session_id,
            lot_label,
            lot_code,
            initiator_role=initiator_role,
            initiator_tg=message.from_user.id,
            operator_tg=operator_tg,
            evaluator_tg=evaluator_tg,
        )
        counterpart_tg = evaluator_tg if initiator_role in {"operator", "admin"} else operator_tg
        if notified:
            logger.info(
                f"Restore request (command) counterpart notified: lot={lot_code} initiator={message.from_user.id} counterpart={counterpart_tg}"
            )
        else:
            logger.info(
                f"Restore request (command) counterpart unavailable: lot={lot_code} initiator={message.from_user.id} counterpart={counterpart_tg}"
            )

    await message.answer(
        _format_restore_prompt_initiator(lot_label, lot_code, initiator_role, notified),
        reply_markup=prompt_markup,
    )


@router.message(F.chat.type == "private", F.text.casefold() == CALL_CMD_VIEW_HISTORY.casefold())
async def view_evaluation_history(message: Message, state: FSMContext):
    await state.clear()
    async with SessionLocal() as session:
        session.expire_on_commit = False
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        if user is None or user.role != "admin":
            await message.answer("Команда доступна только администраторам.")
            return
        cutoff = datetime.now(TIMEZONE) - timedelta(days=1)
        stmt = (
            select(EvaluationSession)
            .where(EvaluationSession.updated_at >= cutoff)
            .order_by(EvaluationSession.updated_at.desc())
        )
        result = await session.execute(stmt)
        sessions = list(result.scalars().all())

    if not sessions:
        await message.answer("За последние 24 часа нет оценок.")
        return

    lines = ["Оценки за последние 24 часа:"]
    lines.extend(_format_session_summary(record) for record in sessions)
    lines.append("Отправьте ID оценки, чтобы просмотреть историю переписки, или «Отмена» для выхода.")
    await message.answer("\n".join(lines))
    await state.set_state(AdminHistoryStates.waiting_for_session_id)


@router.message(
    StateFilter(AdminHistoryStates.waiting_for_session_id),
    F.chat.type == "private",
)
async def handle_history_session_choice(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пожалуйста, укажите ID оценки или «Отмена».")
        return
    if text.casefold() in MANUAL_CANCEL_WORDS:
        await state.clear()
        await message.answer("Просмотр истории отменён.")
        return
    try:
        session_id = int(text)
    except ValueError:
        await message.answer("ID должен быть числом. Попробуйте снова или отправьте «Отмена».")
        return

    async with SessionLocal() as session:
        session.expire_on_commit = False
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        if user is None or user.role != "admin":
            await state.clear()
            await message.answer("Команда доступна только администраторам.")
            return
        session_record = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if session_record is None:
            await message.answer("Оценка с указанным ID не найдена. Введите другой ID или «Отмена».")
            return
        stmt = (
            select(EvaluationMessage)
            .where(EvaluationMessage.session_id == session_id)
            .order_by(EvaluationMessage.created_at.asc())
        )
        result = await session.execute(stmt)
        messages = list(result.scalars().all())

    header_lines = [
        f"История оценки #{session_record.id}",
        f"Лот: {session_record.lot_label}",
        f"Статус: {_status_to_label(session_record.status)}",
        f"Код: {session_record.lot_code}",
        "",
    ]
    if messages:
        history_lines = [_format_history_entry(record) for record in messages]
    else:
        history_lines = ["Сообщений не найдено."]
    history_text = "\n".join(header_lines + history_lines)
    await _send_history_text(message, history_text)
    await message.answer("Отправьте другой ID для просмотра или «Отмена» для выхода.")


@router.message(F.chat.type == "private", F.text == CALL_CMD_MANAGE_EVALUATIONS)
async def manage_evaluations(message: Message):
    user_meta, sessions = await _get_user_and_sessions(message.from_user.id)
    if not user_meta:
        await message.answer("Команда доступна только участникам оценки.")
        return
    if not sessions:
        await message.answer("У вас нет активных оценок.")
        return
    paused_sessions = _load_paused_sessions(message.from_user.id)
    overview = _format_pause_overview(sessions, paused_sessions)
    markup = _build_pause_management_markup(sessions, paused_sessions)
    await message.answer(overview, reply_markup=markup)


@router.callback_query(F.data.startswith(PAUSE_TOGGLE_CALLBACK_PREFIX))
async def toggle_pause_callback(callback: CallbackQuery):
    try:
        session_id = int(callback.data[len(PAUSE_TOGGLE_CALLBACK_PREFIX):])
    except (TypeError, ValueError):
        await callback.answer("Некорректный выбор.", show_alert=True)
        return

    user_meta, sessions = await _get_user_and_sessions(callback.from_user.id)
    if not user_meta or not sessions:
        await callback.answer("У вас нет активных оценок.", show_alert=True)
        return

    session_ids = {session["id"] for session in sessions}
    if session_id not in session_ids:
        await callback.answer("Эта оценка недоступна.", show_alert=True)
        return

    paused_sessions = _load_paused_sessions(callback.from_user.id)
    if session_id in paused_sessions:
        paused_sessions.remove(session_id)
        status_text = "возобновлена"
    else:
        paused_sessions.add(session_id)
        status_text = "поставлена на паузу"
    _save_paused_sessions(callback.from_user.id, paused_sessions)

    overview = _format_pause_overview(sessions, paused_sessions)
    markup = _build_pause_management_markup(sessions, paused_sessions)
    try:
        if callback.message:
            await callback.message.edit_text(overview, reply_markup=markup)
        else:
            await callback.bot.send_message(callback.from_user.id, overview, reply_markup=markup)
    except Exception:
        await callback.bot.send_message(callback.from_user.id, overview, reply_markup=markup)
    await callback.answer(f"Оценка #{session_id} {status_text}.")


@router.callback_query(F.data == PAUSE_RESUME_ALL_CALLBACK)
async def resume_all_callback(callback: CallbackQuery):
    user_meta, sessions = await _get_user_and_sessions(callback.from_user.id)
    if not user_meta or not sessions:
        await callback.answer("У вас нет активных оценок.", show_alert=True)
        return

    _save_paused_sessions(callback.from_user.id, set())
    overview = _format_pause_overview(sessions, set())
    markup = _build_pause_management_markup(sessions, set())
    try:
        if callback.message:
            await callback.message.edit_text(overview, reply_markup=markup)
        else:
            await callback.bot.send_message(callback.from_user.id, overview, reply_markup=markup)
    except Exception:
        await callback.bot.send_message(callback.from_user.id, overview, reply_markup=markup)
    await callback.answer("Все оценки возобновлены.")


@router.message(F.chat.type == "private", F.text == CALL_CMD_RESET_EVALUATIONS)
async def reset_evaluations(message: Message):
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        is_operator = bool(user and (user.role in {"operator", "admin"} or message.from_user.id in Env.ADMIN_IDS))
        if not is_operator:
            await message.answer("Команда доступна только операторам и администраторам.")
            return
        closed_sessions = await EvaluationSessionCRUD.close_all_for_operator(session, user.u_id)
        if not closed_sessions:
            await message.answer("Активных оценок не найдено.")
            return
        label = "Оператор" if user.role == "operator" else "Администратор"
        for session_info in closed_sessions:
            await EvaluationMessageCRUD.create_message(
                session,
                session_info["session_id"],
                "system",
                message.from_user.id,
                "system",
                f"{label} принудительно завершил оценку {session_info['lot_label']} (код {session_info['lot_code']})",
            )
            if session_info["evaluator_tg"]:
                try:
                    await message.bot.send_message(
                        session_info["evaluator_tg"],
                        f"{label} отменил оценку.\n{session_info['lot_label']}\nКод: {session_info['lot_code']}",
                    )
                except Exception:
                    pass
    await message.answer("Все незавершённые оценки остановлены.")


@router.message(F.chat.type == "private")
async def relay_evaluation_message(message: Message):
    if message.text:
        lowered = message.text.casefold()
        if (
            lowered in {
                "начать оценку",
                "завершить оценку",
                CALL_CMD_RESET_EVALUATIONS.casefold(),
                CALL_CMD_MANAGE_EVALUATIONS.casefold(),
            }
            or _text_is_view_history(message.text)
            or message.text.startswith("/")
        ):
            raise SkipHandler()

    user_meta, sessions = await _get_user_and_sessions(message.from_user.id)

    if not user_meta or not sessions:
        logger.debug("Пользователь %s не в активной оценке, пропускаем relay", message.from_user.id)
        raise SkipHandler()

    paused_sessions = _load_paused_sessions(message.from_user.id)
    available_sessions = [session for session in sessions if session["id"] not in paused_sessions]

    if not available_sessions:
        await message.answer(
            "Все ваши оценки сейчас на паузе. Используйте команду "
            f"«{CALL_CMD_MANAGE_EVALUATIONS}», чтобы выбрать активный чат."
        )
        raise SkipHandler()

    message_type, text_to_save, file_id = _extract_message_payload(message)
    html_text = getattr(message, "html_text", None)

    if len(available_sessions) == 1:
        session = available_sessions[0]
        session_id = session["id"]
        target_tg_id = session["counterpart_tg"]
        if target_tg_id is None:
            await message.answer("Собеседник ещё не подключился к этой оценке. Сообщение не отправлено.")
            raise SkipHandler()

        logger.info(
            "Пересылка сообщения от %s (роль: %s) к %s в сессии %s",
            message.from_user.id,
            user_meta["role"],
            target_tg_id,
            session_id,
        )

        await _relay_message_to_counterpart(
            message.bot,
            session_id=session_id,
            counterpart_tg=target_tg_id,
            sender_role=user_meta["role"],
            plain_text=message.text,
            html_text=html_text,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
        )
        await _persist_evaluation_message(
            session_id,
            user_meta["role"],
            message.from_user.id,
            message_type,
            text_to_save,
            file_id,
        )
        raise SkipHandler()

    pending_data = {
        "user_tg_id": message.from_user.id,
        "role": user_meta["role"],
        "from_chat_id": message.chat.id,
        "message_id": message.message_id,
        "plain_text": message.text,
        "html_text": html_text,
        "message_type": message_type,
        "text_to_save": text_to_save,
        "file_id": file_id,
        "sessions": available_sessions,
    }
    token = _store_pending_message(pending_data)
    markup = _build_session_choice_markup(token, available_sessions)
    await message.answer(
        "У вас несколько активных оценок. Выберите, в какой чат отправить сообщение:",
        reply_markup=markup,
    )
    raise SkipHandler()


@router.callback_query(F.data.startswith(SESSION_CHOICE_CALLBACK_PREFIX))
async def choose_session_for_message(callback: CallbackQuery):
    payload = callback.data[len(SESSION_CHOICE_CALLBACK_PREFIX):]
    try:
        token, session_id_raw = payload.split(":", 1)
        session_id = int(session_id_raw)
    except (ValueError, AttributeError):
        await callback.answer("Некорректный выбор.", show_alert=True)
        return

    pending = _load_pending_message(token)
    if not pending:
        await callback.answer("Это сообщение уже обработано или истекло по времени.", show_alert=True)
        return
    if pending.get("user_tg_id") != callback.from_user.id:
        await callback.answer("Вы не можете обрабатывать это сообщение.", show_alert=True)
        return

    session_info = next((entry for entry in pending.get("sessions", []) if entry["id"] == session_id), None)
    if session_info is None:
        await callback.answer("Оценка уже недоступна.", show_alert=True)
        _delete_pending_message(token)
        return

    counterpart_tg = session_info.get("counterpart_tg")
    if counterpart_tg is None:
        async with SessionLocal() as session:
            session_record = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
            if session_record is None or session_record.status != EvaluationSessionCRUD.STATUS_ACTIVE:
                await callback.answer("Эта оценка больше не активна.", show_alert=True)
                _delete_pending_message(token)
                return
            if pending["role"] in {"operator", "admin"}:
                participant = session_record.evaluator
                if participant is None and session_record.evaluator_id is not None:
                    participant = await session_record.awaitable_attrs.evaluator
            else:
                participant = session_record.operator
                if participant is None and session_record.operator_id is not None:
                    participant = await session_record.awaitable_attrs.operator
            counterpart_tg = participant.t_id if participant else None
            session_info["counterpart_tg"] = counterpart_tg

    if counterpart_tg is None:
        await callback.answer("Собеседник ещё не подключился к этой оценке.", show_alert=True)
        return

    await _relay_message_to_counterpart(
        callback.bot,
        session_id=session_id,
        counterpart_tg=counterpart_tg,
        sender_role=pending["role"],
        plain_text=pending.get("plain_text"),
        html_text=pending.get("html_text"),
        from_chat_id=pending["from_chat_id"],
        message_id=pending["message_id"],
    )

    await _persist_evaluation_message(
        session_id,
        pending["role"],
        callback.from_user.id,
        pending.get("message_type", "text"),
        pending.get("text_to_save"),
        pending.get("file_id"),
    )

    _delete_pending_message(token)

    confirmation_text = f"Сообщение отправлено в оценку #{session_id}."
    try:
        if callback.message:
            await callback.message.edit_text(confirmation_text)
        else:
            await callback.bot.send_message(callback.from_user.id, confirmation_text)
    except Exception:
        await callback.bot.send_message(callback.from_user.id, confirmation_text)
    await callback.answer("Сообщение отправлено.")


@router.callback_query(F.data.startswith(SESSION_CANCEL_CALLBACK_PREFIX))
async def cancel_pending_message(callback: CallbackQuery):
    token = callback.data[len(SESSION_CANCEL_CALLBACK_PREFIX):]
    pending = _load_pending_message(token)
    if pending and pending.get("user_tg_id") != callback.from_user.id:
        await callback.answer("Вы не можете отменить это сообщение.", show_alert=True)
        return

    _delete_pending_message(token)
    try:
        if callback.message:
            await callback.message.edit_text("Отправка сообщения отменена.")
        else:
            await callback.bot.send_message(callback.from_user.id, "Отправка сообщения отменена.")
    except Exception:
        await callback.bot.send_message(callback.from_user.id, "Отправка сообщения отменена.")
    await callback.answer("Отмена выполнена.")


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.assessing_defects),
    F.data == "send_assessment",
)
async def handle_send_assessment(callback: CallbackQuery, state: FSMContext):
    """Обработчик отправки результата оператору"""
    user_id = callback.from_user.id
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} отправляет результат")
    
    data = await state.get_data()
    session_id = data.get("session_id")
    base_price = data.get("base_price", 0)
    defect_assessments = data.get("defect_assessments", {})
    defects_to_assess = data.get("defects_to_assess", [])
    evaluation_details = data.get("evaluation_details", {})
    
    # Подсчитываем итоговый вычет
    total_deduction = sum(
        assessment.get("deduction", 0)
        for assessment in defect_assessments.values()
    )
    
    final_price = base_price - total_deduction
    
    # Получаем информацию о товаре
    template_data = evaluation_details.get("template_data", {})
    basic_info = template_data.get("basic_info", {})
    template_title = basic_info.get("title", "Товар")
    
    # Формируем сообщение для оператора
    lines = [
        f"📊 <b>Результат оценки</b>\n",
        f"<b>Товар:</b> {template_title}\n",
        f"💰 <b>Базовая цена:</b> {base_price:,.0f} ₽",
        f"📉 <b>Общий вычет:</b> {total_deduction:,.0f} ₽",
        f"✅ <b>Итоговая цена:</b> {final_price:,.0f} ₽\n",
        "━━━━━━━━━━━━━━━━",
        "<b>Детали по дефектам:</b>\n"
    ]
    
    for defect in defects_to_assess:
        defect_key = f"{defect['tab_id']}:{defect['criterion_id']}"
        if defect_key in defect_assessments:
            assessment = defect_assessments[defect_key]
            deduction = assessment.get("deduction", 0)
            comment = assessment.get("comment", "")
            has_photos = len(assessment.get("photo_ids", [])) > 0
            
            photo_icon = "📷" if has_photos else ""
            lines.append(
                f"• <b>{defect['criterion_title']}:</b> {defect['label']}\n"
                f"  Вычет: <b>{deduction:,.0f} ₽</b> {photo_icon}"
            )
            if comment:
                lines.append(f"  💬 {comment}")
    
    # Получаем operator_tg из БД
    async with SessionLocal() as session:
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not evaluation_session:
            await callback.answer("Ошибка: сессия не найдена.", show_alert=True)
            return
        
        operator_tg = evaluation_session.operator.t_id if evaluation_session.operator else None
        
        if not operator_tg:
            await callback.answer("Ошибка: оператор не найден.", show_alert=True)
            return
    
    # Отправляем оператору результат с кнопками
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Принять товар и завершить", callback_data=f"accept_and_close:{session_id}")
    builder.button(text="➕ Ввести еще дефекты", callback_data=f"add_more_defects:{session_id}")
    builder.button(text="🔄 Отправить на дооценку", callback_data=f"send_for_additional:{session_id}")
    builder.button(text="❌ Отказались", callback_data=f"reject_deal:{session_id}")
    builder.adjust(2, 1, 1)
    
    await callback.bot.send_message(
        operator_tg,
        "\n".join(lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )
    
    # Отправляем фото, если есть
    for defect in defects_to_assess:
        defect_key = f"{defect['tab_id']}:{defect['criterion_id']}"
        if defect_key in defect_assessments:
            assessment = defect_assessments[defect_key]
            photo_ids = assessment.get("photo_ids", [])
            for photo_id in photo_ids:
                try:
                    caption = f"📷 <b>{defect['criterion_title']}</b>\n{defect['label']}"
                    await callback.bot.send_photo(
                        operator_tg,
                        photo_id,
                        caption=caption,
                        parse_mode=ParseMode.HTML
                    )
                except Exception as e:
                    logger.error(f"[EVALUATOR_ASSESSMENT] Ошибка отправки фото оператору: {e}")
    
    # Сохраняем оценку в item_evaluations для подсказок
    try:
        template_object_id = basic_info.get("object_id")
        category_path = basic_info.get("category_path", "")
        
        if template_object_id:
            logger.info(f"[SAVE_EVALUATION] Сохранение оценки: template_object_id={template_object_id}")
            
            async with SessionLocal() as db:
                # Получаем template_id из ItemTemplate
                from sqlalchemy import select
                template_result = await db.execute(
                    select(ItemTemplate).where(ItemTemplate.object_id == template_object_id)
                )
                template_record = template_result.scalars().first()
                
                if template_record:
                    # Извлекаем данные в примитивы
                    template_record_id = template_record.id
                    
                    # Создаем или находим устройство
                    device = await DeviceCRUD.create(
                        db,
                        template_id=template_record_id,
                        template_object_id=template_object_id,
                        category_path=category_path,
                        title=template_title
                    )
                    device_id = device.id
                    
                    # Получаем evaluator_id
                    user_result = await db.execute(
                        select(User).where(User.t_id == user_id)
                    )
                    evaluator = user_result.scalars().first()
                    evaluator_id = evaluator.u_id if evaluator else None
                    
                    # Формируем defect_tabs для сохранения
                    filled_defect_tabs_data = evaluation_details.get("filled_defect_tabs", {})
                    template_defect_tabs = template_data.get("defect_tabs", [])
                    defect_tabs_to_save = []
                    
                    for defect in defects_to_assess:
                        tab_id = defect.get("tab_id")
                        criterion_id = defect.get("criterion_id")
                        
                        # Находим определение в шаблоне для получения options
                        template_tab = next((t for t in template_defect_tabs if t.get('tab_id') == tab_id), None)
                        if not template_tab:
                            continue
                            
                        template_item = next((i for i in template_tab.get('items', []) if i.get('item_id') == criterion_id), None)
                        if not template_item:
                            continue
                        
                        # Находим или создаем вкладку в сохраняемых данных
                        existing_tab = next((t for t in defect_tabs_to_save if t.get('tab_id') == tab_id), None)
                        if not existing_tab:
                            defect_tabs_to_save.append({
                                'tab_id': tab_id,
                                'tab_name': defect.get("tab_name", ""),
                                'items': []
                            })
                            existing_tab = defect_tabs_to_save[-1]
                        
                        # Добавляем item с выбранным вариантом
                        defect_key = f"{tab_id}:{criterion_id}"
                        if defect_key in defect_assessments:
                            # Получаем selected_option_id из исходных данных
                            original_defect_details = filled_defect_tabs_data.get(tab_id, {}).get("defect_details", {})
                            selected_option_id = original_defect_details.get(criterion_id, {}).get("selected_option_id", "")
                            
                            # Копируем определение из шаблона и добавляем выбор
                            item_to_save = template_item.copy()
                            item_to_save['selected_option_id'] = selected_option_id
                            existing_tab['items'].append(item_to_save)
                    
                    # Сохраняем оценку
                    evaluation = await ItemEvaluationCRUD.create(
                        db,
                        device_id=device_id,
                        template_id=template_record_id,
                        template_object_id=template_object_id,
                        evaluator_id=evaluator_id,
                        base_price_rub=base_price,
                        defect_tabs=defect_tabs_to_save,
                        notes=f"Итоговый вычет: {total_deduction} ₽"
                    )
                    evaluation_id = evaluation.id
                    
                    logger.info(f"[SAVE_EVALUATION] Оценка сохранена: evaluation_id={evaluation_id}, device_id={device_id}")
                else:
                    logger.warning(f"[SAVE_EVALUATION] Шаблон не найден: template_object_id={template_object_id}")
        else:
            logger.warning(f"[SAVE_EVALUATION] Нет template_object_id в evaluation_details")
    except Exception as e:
        logger.error(f"[SAVE_EVALUATION] Ошибка сохранения оценки: {e}", exc_info=True)
    
    await callback.answer("✅ Результат отправлен!")
    await callback.message.answer(
        "✅ <b>Результат отправлен оператору!</b>\n\n"
        "Ожидайте решения оператора.",
        parse_mode=ParseMode.HTML
    )
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Результат отправлен оператору {operator_tg} для session_id={session_id}")
    
    # Сохраняем результат оценки в БД
    async with SessionLocal() as session:
        await EvaluationMessageCRUD.create_message(
            session,
            session_id,
            "evaluator",
            user_id,
            "system",
            f"[ASSESSMENT_RESULT] {json.dumps({'base_price': base_price, 'total_deduction': total_deduction, 'final_price': final_price, 'defect_assessments': defect_assessments}, ensure_ascii=False)}",
        )


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.assessing_defects),
    F.data == "send_additional_assessment",
)
async def handle_send_additional_assessment(callback: CallbackQuery, state: FSMContext):
    """Обработчик отправки дооценки дополнительных дефектов оператору"""
    user_id = callback.from_user.id
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} отправляет дооценку")
    
    data = await state.get_data()
    session_id = data.get("session_id")
    defect_assessments = data.get("defect_assessments", {})
    defects_to_assess = data.get("defects_to_assess", [])
    
    # Подсчитываем вычет по дополнительным дефектам
    total_additional_deduction = sum(
        assessment.get("deduction", 0)
        for assessment in defect_assessments.values()
    )
    
    # Формируем сообщение для оператора
    lines = [
        f"📊 <b>Дооценка дополнительных дефектов</b>\n",
        f"📉 <b>Дополнительный вычет:</b> {total_additional_deduction:,.0f} ₽\n",
        "━━━━━━━━━━━━━━━━",
        "<b>Детали:</b>\n"
    ]
    
    for defect in defects_to_assess:
        defect_key = f"{defect['tab_id']}:{defect['criterion_id']}"
        if defect_key in defect_assessments:
            assessment = defect_assessments[defect_key]
            deduction = assessment.get("deduction", 0)
            comment = assessment.get("comment", "")
            has_photos = len(assessment.get("photo_ids", [])) > 0
            
            photo_icon = "📷" if has_photos else ""
            lines.append(
                f"• <b>{defect['criterion_title']}:</b> {defect['label']}\n"
                f"  Вычет: <b>{deduction:,.0f} ₽</b> {photo_icon}"
            )
            if comment:
                lines.append(f"  💬 {comment}")
    
    # Получаем operator_tg из БД
    async with SessionLocal() as session:
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not evaluation_session:
            await callback.answer("Ошибка: сессия не найдена.", show_alert=True)
            return
        
        operator_tg = evaluation_session.operator.t_id if evaluation_session.operator else None
        
        if not operator_tg:
            await callback.answer("Ошибка: оператор не найден.", show_alert=True)
            return
        
        # Сохраняем дооценку
        await EvaluationMessageCRUD.create_message(
            session,
            session_id,
            "evaluator",
            user_id,
            "system",
            f"[ADDITIONAL_ASSESSMENT] {json.dumps({'total_additional_deduction': total_additional_deduction, 'defect_assessments': defect_assessments}, ensure_ascii=False)}",
        )
    
    # Отправляем оператору
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Принять дооценку", callback_data=f"accept_additional:{session_id}")
    builder.button(text="💬 Задать вопрос", callback_data="enable_chat")
    builder.adjust(1)
    
    await callback.bot.send_message(
        operator_tg,
        "\n".join(lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )
    
    # Отправляем фото, если есть
    for defect in defects_to_assess:
        defect_key = f"{defect['tab_id']}:{defect['criterion_id']}"
        if defect_key in defect_assessments:
            assessment = defect_assessments[defect_key]
            photo_ids = assessment.get("photo_ids", [])
            for photo_id in photo_ids:
                try:
                    caption = f"📷 <b>{defect['criterion_title']}</b>\n{defect['label']}"
                    await callback.bot.send_photo(
                        operator_tg,
                        photo_id,
                        caption=caption,
                        parse_mode=ParseMode.HTML
                    )
                except Exception as e:
                    logger.error(f"[EVALUATOR_ASSESSMENT] Ошибка отправки фото оператору: {e}")
    
    await callback.answer("✅ Дооценка отправлена!")
    await callback.message.answer(
        "✅ <b>Дооценка отправлена оператору!</b>\n\n"
        "Ожидайте решения.",
        parse_mode=ParseMode.HTML
    )
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Дооценка отправлена оператору {operator_tg} для session_id={session_id}")


async def _send_additional_defects_to_evaluator(message: Message, session_id: int, template: dict, filled_defect_tabs: dict):
    """Отправить новые дефекты оценщику на дооценку"""
    logger.info(f"[OPERATOR] Отправка дополнительных дефектов оценщику для session_id={session_id}")
    
    async with SessionLocal() as session:
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not evaluation_session:
            await message.answer("Ошибка: сессия не найдена.")
            return
        
        evaluator_tg = evaluation_session.evaluator.t_id if evaluation_session.evaluator else None
        
        if not evaluator_tg:
            await message.answer("Ошибка: оценщик не найден.")
            return
        
        # Сохраняем новые дефекты в системное сообщение
        await EvaluationMessageCRUD.create_message(
            session,
            session_id,
            "operator",
            message.from_user.id if hasattr(message, 'from_user') else 0,
            "system",
            f"[ADDITIONAL_DEFECTS] {json.dumps({'filled_defect_tabs': filled_defect_tabs}, ensure_ascii=False)}",
        )
    
    # Собираем список новых дефектов
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    lines = [
        "📋 <b>Новые дефекты для оценки</b>\n",
        "Оператор нашел дополнительные дефекты при осмотре:\n"
    ]
    
    defects_count = 0
    for tab in sorted_tabs:
        tab_id = tab.get('tab_id')
        tab_name = tab.get('tab_name', 'Без названия')
        
        if tab_id in filled_defect_tabs:
            tab_data = filled_defect_tabs[tab_id]
            defect_details = tab_data.get("defect_details", {})
            
            if defect_details:
                lines.append(f"\n<b>{tab_name}:</b>")
                for criterion_id, defect_info in defect_details.items():
                    if isinstance(defect_info, dict):
                        criterion_title = defect_info.get("criterion_title", "Дефект")
                        label = defect_info.get("label", "")
                        is_custom = defect_info.get("is_custom", False)
                        icon = "✍️" if is_custom else "⚠️"
                        lines.append(f"  {icon} <b>{criterion_title}:</b> {label}")
                        defects_count += 1
    
    builder = InlineKeyboardBuilder()
    builder.button(text="💰 Оценить новые дефекты", callback_data=f"assess_additional:{session_id}")
    builder.button(text="💬 Связаться с оператором", callback_data="enable_chat")
    builder.adjust(1)
    
    await message.bot.send_message(
        evaluator_tg,
        "\n".join(lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )
    
    await message.answer(
        f"✅ <b>Новые дефекты отправлены оценщику!</b>\n\n"
        f"Количество дефектов: {defects_count}\n\n"
        f"Оценщик получил уведомление и может оценить новые дефекты.",
        parse_mode=ParseMode.HTML
    )
    
    logger.info(f"[OPERATOR] Отправлено {defects_count} новых дефектов оценщику {evaluator_tg}")


@router.callback_query(F.data.startswith("assess_additional:"))
async def handle_assess_additional(callback: CallbackQuery, state: FSMContext):
    """Обработчик оценки дополнительных дефектов"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    logger.info(f"[EVALUATOR] Оценщик {user_id} начинает оценку дополнительных дефектов для session_id={session_id}")
    
    async with SessionLocal() as session:
        # Загружаем новые дефекты
        messages = await EvaluationMessageCRUD.get_messages_by_session(session, session_id)
        
        additional_defects = None
        evaluation_details = None
        
        for msg in reversed(messages):  # Ищем с конца (последние сообщения)
            if msg.text and msg.text.startswith("[ADDITIONAL_DEFECTS]"):
                try:
                    json_str = msg.text[len("[ADDITIONAL_DEFECTS] "):]
                    additional_defects = json.loads(json_str)
                    break
                except Exception as e:
                    logger.error(f"[EVALUATOR] Ошибка парсинга дополнительных дефектов: {e}")
            
        # Загружаем оригинальные данные оценки
        for msg in messages:
            if msg.text and msg.text.startswith("[EVALUATION_DATA]"):
                try:
                    json_str = msg.text[len("[EVALUATION_DATA] "):]
                    evaluation_details = json.loads(json_str)
                    break
                except Exception as e:
                    logger.error(f"[EVALUATOR] Ошибка парсинга данных оценки: {e}")
        
        if not additional_defects or not evaluation_details:
            await callback.answer("Ошибка: данные не найдены.", show_alert=True)
            return
    
    await callback.answer()
    
    # Сохраняем данные в state для оценки дополнительных дефектов
    await state.update_data(
        session_id=session_id,
        evaluation_details=evaluation_details,
        filled_defect_tabs_additional=additional_defects.get("filled_defect_tabs", {}),
        defect_assessments={},  # Новые оценки дополнительных дефектов
        is_additional_assessment=True,
    )
    
    # Запрашиваем оценку дополнительных дефектов (без запроса базовой цены)
    await _start_additional_defect_assessment(callback.message, state)


async def _start_additional_defect_assessment(message: Message, state: FSMContext):
    """Начать оценку дополнительных дефектов (без запроса базовой цены)"""
    data = await state.get_data()
    evaluation_details = data.get("evaluation_details", {})
    filled_defect_tabs_additional = data.get("filled_defect_tabs_additional", {})
    template_data = evaluation_details.get("template_data", {})
    
    # Собираем дефекты для оценки
    defects_to_assess = []
    
    defect_tabs = template_data.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    for tab in sorted_tabs:
        tab_id = tab.get('tab_id')
        tab_name = tab.get('tab_name', 'Без названия')
        
        if tab_id in filled_defect_tabs_additional:
            tab_data = filled_defect_tabs_additional[tab_id]
            defect_details = tab_data.get("defect_details", {})
            
            for criterion_id, defect_info in defect_details.items():
                if isinstance(defect_info, dict):
                    defects_to_assess.append({
                        "tab_id": tab_id,
                        "tab_name": tab_name,
                        "criterion_id": criterion_id,
                        "criterion_title": defect_info.get("criterion_title", "Дефект"),
                        "label": defect_info.get("label", ""),
                        "is_custom": defect_info.get("is_custom", False),
                    })
    
    if not defects_to_assess:
        await message.answer("Ошибка: дефекты не найдены.")
        return
    
    await message.answer(
        f"💰 <b>Оценка дополнительных дефектов</b>\n\n"
        f"Найдено новых дефектов: <b>{len(defects_to_assess)}</b>\n\n"
        f"Укажите вычет для каждого дефекта.",
        parse_mode=ParseMode.HTML
    )
    
    # Сохраняем список дефектов
    await state.update_data(
        defects_to_assess=defects_to_assess,
        current_defect_index=0,
    )
    
    # Показываем первый дефект
    await _show_defect_for_assessment(message, state, defects_to_assess[0], 0, len(defects_to_assess))


@router.callback_query(F.data.startswith("accept_additional:"))
async def handle_accept_additional(callback: CallbackQuery, state: FSMContext):
    """Обработчик принятия дооценки"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    logger.info(f"[OPERATOR] Оператор {user_id} принял дооценку для session_id={session_id}")
    
    await callback.answer("✅ Дооценка принята")
    await callback.message.edit_text(
        f"{callback.message.text}\n\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"✅ <b>Дооценка принята оператором</b>",
        parse_mode=ParseMode.HTML
    )
    
    logger.info(f"[OPERATOR] Дооценка принята для session_id={session_id}")


@router.callback_query(F.data.startswith("continue_acceptance:"))
async def handle_continue_acceptance(callback: CallbackQuery, state: FSMContext):
    """Обработчик 'Продолжить приемку' - оператор может добавить новые дефекты"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    logger.info(f"[OPERATOR] Оператор {user_id} продолжает приемку для session_id={session_id}")
    
    async with SessionLocal() as session:
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not evaluation_session:
            await callback.answer("Ошибка: сессия не найдена.", show_alert=True)
            return
        
        # Загружаем данные оценки
        messages = await EvaluationMessageCRUD.get_messages_by_session(session, session_id)
        evaluation_details = None
        for msg in messages:
            if msg.text and msg.text.startswith("[EVALUATION_DATA]"):
                try:
                    json_str = msg.text[len("[EVALUATION_DATA] "):]
                    evaluation_details = json.loads(json_str)
                    break
                except Exception as e:
                    logger.error(f"[OPERATOR] Ошибка парсинга данных оценки: {e}")
        
        if not evaluation_details:
            await callback.answer("Ошибка: данные оценки не найдены.", show_alert=True)
            return
    
    await callback.answer()
    
    # Переводим оператора в режим добавления дефектов
    await state.update_data(
        session_id=session_id,
        template_data=evaluation_details.get("template_data", {}),
        filled_attributes=evaluation_details.get("filled_attributes", {}),
        filled_defect_tabs=evaluation_details.get("filled_defect_tabs", {}),
        is_additional_defects=True,  # Флаг что это дополнительные дефекты
    )
    
    # Показываем список вкладок дефектов
    template = evaluation_details.get("template_data", {})
    await state.set_state(EvaluationSetupStates.choosing_defect_tab)
    await _show_defect_tabs(callback.message, state, template)


@router.callback_query(F.data.startswith("add_more_defects:"))
async def handle_add_more_defects(callback: CallbackQuery, state: FSMContext):
    """Обработчик 'Ввести еще дефекты' - оператор добавляет новые дефекты"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    
    async with SessionLocal() as session:
        # Проверяем права
        user = await UserCRUD.fetch_user_by_tg_id(session, user_id)
        if not user or user.role not in {"operator", "admin"}:
            await callback.answer("Только оператор может добавлять дефекты.", show_alert=True)
            return
        
        # Получаем сессию оценки
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not evaluation_session:
            await callback.answer("Оценка не найдена.", show_alert=True)
            return
        
        # Получаем данные оценки
        messages = await EvaluationMessageCRUD.get_messages_by_session(session, session_id)
        evaluation_details = None
        for msg in messages:
            if msg.text and msg.text.startswith("[EVALUATION_DATA]"):
                try:
                    json_str = msg.text[len("[EVALUATION_DATA] "):]
                    evaluation_details = json.loads(json_str)
                    break
                except Exception as e:
                    logger.error(f"[OPERATOR] Ошибка парсинга данных оценки: {e}")
        
        if not evaluation_details:
            await callback.answer("Данные оценки не найдены.", show_alert=True)
            return
    
    await callback.answer("Добавление дефектов...")
    
    # Сохраняем данные в state для добавления дефектов
    await state.update_data(
        session_id=session_id,
        evaluation_details=evaluation_details,
        is_adding_defects=True
    )
    
    # Показываем форму добавления дефектов
    template_data = evaluation_details.get("template_data", {})
    await state.set_state(EvaluationSetupStates.choosing_defect_tab)
    await _show_defect_tabs(callback.message, state, template_data)
    
    logger.info(f"[OPERATOR] Оператор {user_id} добавляет дефекты к session_id={session_id}")


@router.callback_query(F.data.startswith("send_for_additional:"))
async def handle_send_for_additional(callback: CallbackQuery):
    """Обработчик 'Отправить на дооценку' - оператор отправляет обратно оценщику"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    
    async with SessionLocal() as session:
        # Проверяем права
        user = await UserCRUD.fetch_user_by_tg_id(session, user_id)
        if not user or user.role not in {"operator", "admin"}:
            await callback.answer("Только оператор может отправить на дооценку.", show_alert=True)
            return
        
        # Получаем сессию оценки
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not evaluation_session:
            await callback.answer("Оценка не найдена.", show_alert=True)
            return
        
        evaluator_tg = evaluation_session.evaluator.t_id if evaluation_session.evaluator else None
        lot_label = evaluation_session.lot_label
        
        if not evaluator_tg:
            await callback.answer("Оценщик не найден.", show_alert=True)
            return
        
        # Сохраняем событие
        await EvaluationMessageCRUD.create_message(
            session,
            session_id,
            "operator",
            user_id,
            "system",
            "[REQUEST_ADDITIONAL] Оператор запросил дооценку",
        )
    
    # Уведомляем оценщика о дооценке
    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Продолжить оценку", callback_data=f"continue_evaluation:{session_id}")
    builder.adjust(1)
    
    await callback.bot.send_message(
        evaluator_tg,
        f"🔄 <b>Запрос на дооценку</b>\n\n"
        f"<b>Лот:</b> {lot_label}\n\n"
        f"Оператор добавил новые дефекты или запросил переоценку.\n"
        f"Нажмите кнопку ниже, чтобы продолжить:",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )
    
    await callback.answer("✅ Отправлено на дооценку")
    await callback.message.edit_text(
        f"{callback.message.text}\n\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"🔄 <b>Отправлено на дооценку оценщику</b>",
        parse_mode=ParseMode.HTML
    )
    
    logger.info(f"[OPERATOR] Оценка #{session_id} отправлена на дооценку оценщику {evaluator_tg}")


@router.callback_query(F.data.startswith("continue_evaluation:"))
async def handle_continue_evaluation(callback: CallbackQuery, state: FSMContext):
    """Обработчик 'Продолжить оценку' - оценщик продолжает или редактирует оценку"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    
    async with SessionLocal() as session:
        # Проверяем права
        user = await UserCRUD.fetch_user_by_tg_id(session, user_id)
        if not user or user.role != "evaluator":
            await callback.answer("Только оценщик может продолжить оценку.", show_alert=True)
            return
        
        # Получаем сессию оценки
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not evaluation_session:
            await callback.answer("Оценка не найдена.", show_alert=True)
            return
        
        # Получаем данные оценки
        messages = await EvaluationMessageCRUD.get_messages_by_session(session, session_id)
        evaluation_details = None
        previous_assessment = None
        
        for msg in messages:
            if msg.text:
                if msg.text.startswith("[EVALUATION_DATA]"):
                    try:
                        json_str = msg.text[len("[EVALUATION_DATA] "):]
                        evaluation_details = json.loads(json_str)
                    except Exception as e:
                        logger.error(f"[EVALUATOR] Ошибка парсинга evaluation_details: {e}")
                elif msg.text.startswith("[ASSESSMENT_RESULT]"):
                    try:
                        json_str = msg.text[len("[ASSESSMENT_RESULT] "):]
                        previous_assessment = json.loads(json_str)
                    except Exception as e:
                        logger.error(f"[EVALUATOR] Ошибка парсинга previous_assessment: {e}")
        
        if not evaluation_details:
            await callback.answer("Данные оценки не найдены.", show_alert=True)
            return
    
    await callback.answer("Загрузка оценки...")
    
    # Восстанавливаем состояние оценки
    template_data = evaluation_details.get("template_data", {})
    filled_defect_tabs = evaluation_details.get("filled_defect_tabs", {})
    
    # Получаем дефекты для оценки
    defects_to_assess = []
    defect_tabs = template_data.get("defect_tabs", [])
    
    for tab in sorted(defect_tabs, key=lambda x: x.get('sort_order', 0)):
        tab_id = tab.get('tab_id')
        tab_name = tab.get('tab_name', 'Без названия')
        
        if tab_id in filled_defect_tabs:
            tab_data = filled_defect_tabs[tab_id]
            defect_details = tab_data.get("defect_details", {})
            
            for criterion_id, defect_info in defect_details.items():
                if isinstance(defect_info, dict):
                    defects_to_assess.append({
                        'tab_id': tab_id,
                        'tab_name': tab_name,
                        'criterion_id': criterion_id,
                        'criterion_title': defect_info.get('criterion_title', 'Дефект'),
                        'label': defect_info.get('label', ''),
                        'is_custom': defect_info.get('is_custom', False),
                    })
    
    # Восстанавливаем предыдущие оценки дефектов, если есть
    defect_assessments = {}
    base_price = 0
    
    if previous_assessment:
        base_price = previous_assessment.get('base_price', 0)
        defect_assessments = previous_assessment.get('defect_assessments', {})
    
    # Сохраняем в state
    await state.update_data(
        session_id=session_id,
        evaluation_details=evaluation_details,
        base_price=base_price,
        defects_to_assess=defects_to_assess,
        defect_assessments=defect_assessments,
        is_additional_assessment=True
    )
    
    # Показываем меню редактирования
    await _show_evaluation_edit_menu(callback.message, state)
    
    logger.info(f"[EVALUATOR] Оценщик {user_id} продолжает оценку session_id={session_id}")


async def _show_evaluation_edit_menu(message: Message, state: FSMContext):
    """Показать меню редактирования оценки с возможностью изменить любой параметр"""
    data = await state.get_data()
    base_price = data.get("base_price", 0)
    defects_to_assess = data.get("defects_to_assess", [])
    defect_assessments = data.get("defect_assessments", {})
    
    # Подсчитываем статистику
    total_defects = len(defects_to_assess)
    assessed_defects = len([d for d in defects_to_assess 
                           if f"{d['tab_id']}:{d['criterion_id']}" in defect_assessments])
    unassessed_defects = total_defects - assessed_defects
    
    total_deduction = sum(
        assessment.get("deduction", 0)
        for assessment in defect_assessments.values()
    )
    final_price = base_price - total_deduction
    
    # Формируем текст
    lines = [
        "🔄 <b>Редактирование оценки</b>\n",
        f"💰 Базовая цена: <b>{base_price:,.0f} ₽</b>",
        f"📊 Дефектов оценено: <b>{assessed_defects}/{total_defects}</b>",
    ]
    
    if unassessed_defects > 0:
        lines.append(f"⚠️ <b>Не оценено: {unassessed_defects} шт.</b>")
    
    lines.extend([
        f"📉 Общий вычет: <b>{total_deduction:,.0f} ₽</b>",
        f"✅ <b>Итоговая цена: {final_price:,.0f} ₽</b>\n",
        "Выберите действие:"
    ])
    
    # Создаем кнопки
    builder = InlineKeyboardBuilder()
    
    # Кнопка изменить базовую цену
    builder.button(text="💰 Изменить базовую цену", callback_data="edit_base_price")
    
    # Кнопка оценить необцененные (если есть)
    if unassessed_defects > 0:
        builder.button(text=f"➕ Оценить новые ({unassessed_defects})", callback_data="assess_new_defects")
    
    # Кнопка редактировать оцененные (если есть)
    if assessed_defects > 0:
        builder.button(text=f"✏️ Изменить оценку дефекта", callback_data="edit_defect_assessment")
    
    # Кнопка отправить результат
    builder.button(text="✅ Отправить результат оператору", callback_data="send_assessment")
    
    builder.adjust(1)
    
    await state.set_state(EvaluatorAssessmentStates.assessing_defects)
    
    await message.answer(
        "\n".join(lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.assessing_defects),
    F.data == "edit_base_price"
)
async def handle_edit_base_price(callback: CallbackQuery, state: FSMContext):
    """Обработчик изменения базовой цены"""
    await callback.answer()
    
    data = await state.get_data()
    current_price = data.get("base_price", 0)
    
    await state.set_state(EvaluatorAssessmentStates.waiting_base_price)
    
    await callback.message.answer(
        f"💰 <b>Изменение базовой цены</b>\n\n"
        f"Текущая цена: <b>{current_price:,.0f} ₽</b>\n\n"
        f"Укажите новую цену товара в идеальном состоянии:",
        parse_mode=ParseMode.HTML
    )


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.assessing_defects),
    F.data == "assess_new_defects"
)
async def handle_assess_new_defects(callback: CallbackQuery, state: FSMContext):
    """Обработчик оценки новых (необцененных) дефектов"""
    await callback.answer("Загрузка необцененных дефектов...")
    
    data = await state.get_data()
    defects_to_assess = data.get("defects_to_assess", [])
    defect_assessments = data.get("defect_assessments", {})
    
    # Находим необцененные дефекты
    unassessed = []
    for defect in defects_to_assess:
        defect_key = f"{defect['tab_id']}:{defect['criterion_id']}"
        if defect_key not in defect_assessments:
            unassessed.append(defect)
    
    if not unassessed:
        await callback.message.answer("Все дефекты уже оценены!")
        await _show_evaluation_edit_menu(callback.message, state)
        return
    
    # Показываем первый необцененный дефект
    await state.update_data(current_defect_index=defects_to_assess.index(unassessed[0]))
    await _show_defect_for_assessment(callback.message, state, unassessed[0], 0, len(unassessed))


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.assessing_defects),
    F.data == "edit_defect_assessment"
)
async def handle_edit_defect_assessment(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора дефекта для редактирования"""
    await callback.answer()
    
    data = await state.get_data()
    defects_to_assess = data.get("defects_to_assess", [])
    defect_assessments = data.get("defect_assessments", {})
    
    # Показываем список оцененных дефектов
    builder = InlineKeyboardBuilder()
    
    for idx, defect in enumerate(defects_to_assess):
        defect_key = f"{defect['tab_id']}:{defect['criterion_id']}"
        if defect_key in defect_assessments:
            assessment = defect_assessments[defect_key]
            deduction = assessment.get("deduction", 0)
            button_text = f"{defect['criterion_title']}: {deduction:,.0f} ₽"
            builder.button(text=button_text, callback_data=f"redit_defect:{idx}")
    
    builder.button(text="◀️ Назад", callback_data="back_to_edit_menu")
    builder.adjust(1)
    
    await callback.message.answer(
        "✏️ <b>Выберите дефект для редактирования:</b>",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.assessing_defects),
    F.data.startswith("redit_defect:")
)
async def handle_redit_defect(callback: CallbackQuery, state: FSMContext):
    """Обработчик редактирования конкретного дефекта"""
    try:
        defect_index = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    await callback.answer()
    
    data = await state.get_data()
    defects_to_assess = data.get("defects_to_assess", [])
    
    if defect_index >= len(defects_to_assess):
        await callback.answer("Дефект не найден.", show_alert=True)
        return
    
    defect = defects_to_assess[defect_index]
    
    # Показываем форму для переоценки этого дефекта
    await state.update_data(current_defect_index=defect_index, is_editing_defect=True)
    await _show_defect_for_assessment(callback.message, state, defect, defect_index, len(defects_to_assess))


@router.callback_query(
    StateFilter(EvaluatorAssessmentStates.assessing_defects),
    F.data == "back_to_edit_menu"
)
async def handle_back_to_edit_menu(callback: CallbackQuery, state: FSMContext):
    """Вернуться в меню редактирования"""
    await callback.answer()
    await _show_evaluation_edit_menu(callback.message, state)


@router.callback_query(F.data.startswith("accept_and_close:"))
async def handle_accept_and_close(callback: CallbackQuery):
    """Обработчик 'Принять товар и завершить' - оператор принимает товар и закрывает оценку"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    
    async with SessionLocal() as session:
        # Проверяем права (только оператор/admin)
        user = await UserCRUD.fetch_user_by_tg_id(session, user_id)
        if not user or user.role not in {"operator", "admin"}:
            await callback.answer("Только оператор может завершить оценку.", show_alert=True)
            return
        
        # Получаем сессию оценки
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not evaluation_session:
            await callback.answer("Оценка не найдена.", show_alert=True)
            return
        
        # Получаем данные оценщика
        evaluator_tg = evaluation_session.evaluator.t_id if evaluation_session.evaluator else None
        lot_label = evaluation_session.lot_label
        
        # Закрываем оценку как успешную
        await EvaluationSessionCRUD.close_request(session, evaluation_session)
        
        # Сохраняем событие
        await EvaluationMessageCRUD.create_message(
            session,
            session_id,
            "operator",
            user_id,
            "system",
            "[DEAL_ACCEPTED] Оператор принял товар и завершил оценку",
        )
    
    await callback.answer("✅ Товар принят!")
    await callback.message.edit_text(
        f"✅ <b>Товар принят! Оценка завершена</b>\n\n{callback.message.text}",
        parse_mode=ParseMode.HTML
    )
    
    # Уведомляем оценщика
    if evaluator_tg:
        try:
            await callback.bot.send_message(
                evaluator_tg,
                f"✅ <b>Оператор принял товар!</b>\n\n"
                f"<b>Лот:</b> {lot_label}\n\n"
                f"Оценка успешно завершена.",
                parse_mode=ParseMode.HTML
            )
        except Exception as e:
            logger.error(f"[OPERATOR] Ошибка отправки уведомления оценщику {evaluator_tg}: {e}")
    
    logger.info(f"[OPERATOR] Товар принят, оценка #{session_id} успешно завершена оператором {user_id}")


@router.callback_query(F.data.startswith("reject_deal:"))
async def handle_reject_deal(callback: CallbackQuery, state: FSMContext):
    """Обработчик 'Отказались' - сохранить оценку как провальную"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    logger.info(f"[OPERATOR] Оператор {user_id} отказался от сделки для session_id={session_id}")
    
    # Сохраняем отметку о провале
    async with SessionLocal() as session:
        await EvaluationMessageCRUD.create_message(
            session,
            session_id,
            "operator",
            user_id,
            "system",
            "[DEAL_REJECTED] Оператор отказался от сделки",
        )
        
        # Закрываем сессию
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if evaluation_session:
            await EvaluationSessionCRUD.close_request(session, evaluation_session)
    
    await callback.answer("✅ Отмечено как отказ")
    await callback.message.edit_text(
        f"{callback.message.text}\n\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"❌ <b>Сделка отклонена оператором</b>",
        parse_mode=ParseMode.HTML
    )
    
    logger.info(f"[OPERATOR] Сделка отклонена для session_id={session_id}")


@router.callback_query(F.data.startswith("dispute_assess:"))
async def handle_dispute_assessment(callback: CallbackQuery, state: FSMContext):
    """Обработчик 'Оспорить' - отправить сообщение оценщику и запросить переоценку"""
    try:
        session_id = int(callback.data.split(":")[-1])
    except (ValueError, IndexError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    user_id = callback.from_user.id
    logger.info(f"[OPERATOR] Оператор {user_id} оспаривает оценку для session_id={session_id}")
    
    # Сохраняем session_id для отправки сообщения
    await state.update_data(
        dispute_session_id=session_id,
    )
    await state.set_state(EvaluationSetupStates.filling_card)  # Временное состояние
    
    builder = InlineKeyboardBuilder()
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await callback.answer()
    await callback.message.answer(
        "💬 <b>Оспаривание оценки</b>\n\n"
        "Напишите сообщение для оценщика, объясняя причину оспаривания:\n\n"
        "Это сообщение будет отправлено оценщику, и он сможет пересмотреть свою оценку.",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.message(
    StateFilter(EvaluationSetupStates.filling_card),
    F.content_type == "text",
)
async def handle_dispute_message_text(message: Message, state: FSMContext):
    """Обработчик текста оспаривания (только если есть dispute_session_id)"""
    data = await state.get_data()
    dispute_session_id = data.get("dispute_session_id")
    
    if not dispute_session_id:
        # Это не сообщение оспаривания, пропускаем
        raise SkipHandler()
    
    user_id = message.from_user.id
    dispute_text = message.text.strip()
    
    logger.info(f"[OPERATOR] Оператор {user_id} отправляет оспаривание: {dispute_text[:50]}...")
    
    async with SessionLocal() as session:
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, dispute_session_id)
        if not evaluation_session:
            await message.answer("Ошибка: сессия не найдена.")
            await state.clear()
            return
        
        evaluator_tg = evaluation_session.evaluator.t_id if evaluation_session.evaluator else None
        
        if not evaluator_tg:
            await message.answer("Ошибка: оценщик не найден.")
            await state.clear()
            return
        
        # Сохраняем сообщение оспаривания
        await EvaluationMessageCRUD.create_message(
            session,
            dispute_session_id,
            "operator",
            user_id,
            "text",
            f"[DISPUTE] {dispute_text}",
        )
        
        # Загружаем данные оценки для повторной оценки
        messages = await EvaluationMessageCRUD.get_messages_by_session(session, dispute_session_id)
        evaluation_details = None
        for msg in messages:
            if msg.text and msg.text.startswith("[EVALUATION_DATA]"):
                try:
                    json_str = msg.text[len("[EVALUATION_DATA] "):]
                    evaluation_details = json.loads(json_str)
                    break
                except Exception as e:
                    logger.error(f"[OPERATOR] Ошибка парсинга данных оценки: {e}")
    
    # Отправляем оценщику сообщение с запросом на переоценку
    builder = InlineKeyboardBuilder()
    builder.button(text="💰 Пересмотреть оценку", callback_data=f"{START_ASSESSMENT_CALLBACK}:{dispute_session_id}")
    builder.button(text="💬 Ответить оператору", callback_data="enable_chat")
    builder.adjust(1)
    
    await message.bot.send_message(
        evaluator_tg,
        f"💬 <b>Оператор оспаривает вашу оценку</b>\n\n"
        f"Сообщение оператора:\n"
        f"<i>{dispute_text}</i>\n\n"
        f"Пожалуйста, пересмотрите свою оценку или свяжитесь с оператором.",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )
    
    await message.answer(
        "✅ Сообщение отправлено оценщику!\n\n"
        "Оценщик получил уведомление и может пересмотреть свою оценку."
    )
    
    # Очищаем временные данные
    await state.update_data(dispute_session_id=None)
    await state.clear()
    
    logger.info(f"[OPERATOR] Оспаривание отправлено оценщику {evaluator_tg} для session_id={dispute_session_id}")


@router.callback_query(F.data == "enable_chat")
async def handle_enable_chat(callback: CallbackQuery, state: FSMContext):
    """Обработчик включения чата с оператором"""
    user_id = callback.from_user.id
    
    data = await state.get_data()
    session_id = data.get("session_id") or data.get("chat_session_id")
    
    if not session_id:
        await callback.answer("Ошибка: сессия не найдена.", show_alert=True)
        return
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} включил чат для session_id={session_id}")
    
    # Переводим в режим чата
    await state.set_state(EvaluatorAssessmentStates.in_chat_mode)
    await state.update_data(chat_session_id=session_id)
    
    # Создаем кнопку для возврата к оценке
    builder = InlineKeyboardBuilder()
    builder.button(text="◀️ Вернуться к оценке", callback_data="return_to_evaluation")
    builder.adjust(1)
    
    await callback.answer("✅ Чат включен!")
    await callback.message.answer(
        "💬 <b>Чат с оператором активирован</b>\n\n"
        "Теперь все ваши сообщения будут пересылаться оператору.\n\n"
        "Чтобы вернуться к оценке, нажмите кнопку ниже или отправьте команду /return_to_evaluation",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.callback_query(F.data == "return_to_evaluation", StateFilter(EvaluatorAssessmentStates.in_chat_mode))
async def handle_return_to_evaluation_button(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки возврата к оценке из режима чата"""
    user_id = callback.from_user.id
    
    data = await state.get_data()
    session_id = data.get("chat_session_id") or data.get("session_id")
    
    if not session_id:
        await callback.answer("Ошибка: сессия не найдена.", show_alert=True)
        return
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} вернулся к оценке из чата для session_id={session_id}")
    
    # Выходим из режима чата, очищаем состояние и сохраняем session_id
    await state.clear()
    await state.update_data(session_id=session_id)
    
    await callback.answer("✅ Возвращаемся к оценке")
    
    # Создаем кнопку для повторного запуска оценки
    builder = InlineKeyboardBuilder()
    builder.button(text="▶️ Продолжить оценку", callback_data=f"{START_ASSESSMENT_CALLBACK}:{session_id}")
    builder.button(text="💬 Вернуться в чат", callback_data="enable_chat")
    builder.adjust(1)
    
    await callback.message.answer(
        "✅ <b>Вы вернулись к оценке</b>\n\n"
        "Режим чата отключен. Вы можете продолжить работу с оценкой, нажав кнопку ниже.",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.message(Command("return_to_evaluation"), StateFilter(EvaluatorAssessmentStates.in_chat_mode))
async def handle_return_to_evaluation_command(message: Message, state: FSMContext):
    """Обработчик команды возврата к оценке из режима чата"""
    user_id = message.from_user.id
    
    data = await state.get_data()
    session_id = data.get("chat_session_id") or data.get("session_id")
    
    if not session_id:
        await message.answer("❌ Ошибка: сессия не найдена.")
        return
    
    logger.info(f"[EVALUATOR_ASSESSMENT] Оценщик {user_id} вернулся к оценке из чата для session_id={session_id}")
    
    # Выходим из режима чата, очищаем состояние и сохраняем session_id
    await state.clear()
    await state.update_data(session_id=session_id)
    
    # Создаем кнопку для повторного запуска оценки
    builder = InlineKeyboardBuilder()
    builder.button(text="▶️ Продолжить оценку", callback_data=f"{START_ASSESSMENT_CALLBACK}:{session_id}")
    builder.button(text="💬 Вернуться в чат", callback_data="enable_chat")
    builder.adjust(1)
    
    await message.answer(
        "✅ <b>Вы вернулись к оценке</b>\n\n"
        "Режим чата отключен. Вы можете продолжить работу с оценкой, нажав кнопку ниже.",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


async def export_evaluation_to_json(session_id: int) -> dict:
    """Экспортировать завершенную оценку в JSON формат"""
    logger.info(f"[EXPORT] Экспорт оценки для session_id={session_id}")
    
    async with SessionLocal() as session:
        # Получаем сессию оценки
        evaluation_session = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if not evaluation_session:
            logger.error(f"[EXPORT] Сессия {session_id} не найдена")
            return None
        
        # Получаем все сообщения
        messages = await EvaluationMessageCRUD.get_messages_by_session(session, session_id)
        
        # Ищем данные оценки
        evaluation_details = None
        assessment_result = None
        additional_defects = []
        additional_assessments = []
        
        for msg in messages:
            if not msg.text:
                continue
            
            if msg.text.startswith("[EVALUATION_DATA]"):
                try:
                    json_str = msg.text[len("[EVALUATION_DATA] "):]
                    evaluation_details = json.loads(json_str)
                except Exception as e:
                    logger.error(f"[EXPORT] Ошибка парсинга EVALUATION_DATA: {e}")
            
            elif msg.text.startswith("[ASSESSMENT_RESULT]"):
                try:
                    json_str = msg.text[len("[ASSESSMENT_RESULT] "):]
                    assessment_result = json.loads(json_str)
                except Exception as e:
                    logger.error(f"[EXPORT] Ошибка парсинга ASSESSMENT_RESULT: {e}")
            
            elif msg.text.startswith("[ADDITIONAL_DEFECTS]"):
                try:
                    json_str = msg.text[len("[ADDITIONAL_DEFECTS] "):]
                    additional_defects.append(json.loads(json_str))
                except Exception as e:
                    logger.error(f"[EXPORT] Ошибка парсинга ADDITIONAL_DEFECTS: {e}")
            
            elif msg.text.startswith("[ADDITIONAL_ASSESSMENT]"):
                try:
                    json_str = msg.text[len("[ADDITIONAL_ASSESSMENT] "):]
                    additional_assessments.append(json.loads(json_str))
                except Exception as e:
                    logger.error(f"[EXPORT] Ошибка парсинга ADDITIONAL_ASSESSMENT: {e}")
        
        if not evaluation_details:
            logger.error(f"[EXPORT] Данные оценки не найдены для session_id={session_id}")
            return None
        
        # Собираем итоговый JSON
        template_data = evaluation_details.get("template_data", {})
        filled_attributes = evaluation_details.get("filled_attributes", {})
        filled_defect_tabs = evaluation_details.get("filled_defect_tabs", {})
        basic_info = template_data.get("basic_info", {})
        
        # Добавляем дополнительные дефекты, если были
        for add_def in additional_defects:
            additional_tabs = add_def.get("filled_defect_tabs", {})
            for tab_id, tab_data in additional_tabs.items():
                if tab_id not in filled_defect_tabs:
                    filled_defect_tabs[tab_id] = tab_data
                else:
                    # Объединяем дефекты
                    existing_details = filled_defect_tabs[tab_id].get("defect_details", {})
                    new_details = tab_data.get("defect_details", {})
                    existing_details.update(new_details)
        
        # Формируем итоговый JSON в формате базового шаблона
        result = {
            "type": "evaluation",
            "schema_version": "2.0",
            "evaluation_id": str(uuid.uuid4()),
            "created_at": datetime.now().isoformat(),
            "session_id": session_id,
            "lot_code": evaluation_session.lot_code,
            "lot_label": evaluation_session.lot_label,
            "template": {
                "object_id": basic_info.get("object_id", ""),
                "title": basic_info.get("title", ""),
                "category_path": basic_info.get("category_path", ""),
            },
            "device": {
                "model": filled_attributes.get("model", ""),
                "serial_number": filled_attributes.get("serial_number"),
                "attributes": filled_attributes,
                "defects": {}
            },
            "evaluator_data": {}
        }
        
        # Заполняем дефекты
        for tab_id, tab_data in filled_defect_tabs.items():
            defect_details = tab_data.get("defect_details", {})
            if defect_details:
                result["device"]["defects"][tab_id] = {
                    "defect_details": defect_details
                }
                # Добавляем простые ссылки на option_id
                for criterion_id, defect_info in defect_details.items():
                    if isinstance(defect_info, dict):
                        option_id = defect_info.get("option_id")
                        if option_id:
                            result["device"]["defects"][tab_id][criterion_id] = option_id
        
        # Добавляем данные оценщика
        if assessment_result:
            base_price = assessment_result.get("base_price", 0)
            total_deduction = assessment_result.get("total_deduction", 0)
            final_price = assessment_result.get("final_price", 0)
            defect_assessments = assessment_result.get("defect_assessments", {})
            
            price_adjustments = []
            
            # Формируем вычеты по дефектам
            for defect_key, assessment in defect_assessments.items():
                tab_id, criterion_id = defect_key.split(":", 1)
                deduction = assessment.get("deduction", 0)
                comment = assessment.get("comment", "")
                photo_ids = assessment.get("photo_ids", [])
                
                # Получаем информацию о дефекте
                defect_label = ""
                criterion_title = ""
                if tab_id in filled_defect_tabs:
                    tab_data = filled_defect_tabs[tab_id]
                    defect_details = tab_data.get("defect_details", {})
                    if criterion_id in defect_details:
                        defect_info = defect_details[criterion_id]
                        defect_label = defect_info.get("label", "")
                        criterion_title = defect_info.get("criterion_title", "")
                
                adjustment = {
                    "defect_key": defect_key,
                    "tab_id": tab_id,
                    "criterion_id": criterion_id,
                    "criterion_title": criterion_title,
                    "defect_label": defect_label,
                    "deduction_rub": deduction,
                    "comment": comment,
                    "photo_ids": photo_ids,
                }
                price_adjustments.append(adjustment)
            
            # Добавляем дополнительные вычеты
            for add_assess in additional_assessments:
                add_defect_assessments = add_assess.get("defect_assessments", {})
                for defect_key, assessment in add_defect_assessments.items():
                    tab_id, criterion_id = defect_key.split(":", 1)
                    deduction = assessment.get("deduction", 0)
                    comment = assessment.get("comment", "")
                    photo_ids = assessment.get("photo_ids", [])
                    
                    adjustment = {
                        "defect_key": defect_key,
                        "tab_id": tab_id,
                        "criterion_id": criterion_id,
                        "deduction_rub": deduction,
                        "comment": comment,
                        "photo_ids": photo_ids,
                        "is_additional": True,
                    }
                    price_adjustments.append(adjustment)
            
            result["evaluator_data"] = {
                "base_price_rub": base_price,
                "total_deduction_rub": total_deduction,
                "final_price_rub": final_price,
                "price_adjustments": price_adjustments,
                "evaluator_id": evaluation_session.evaluator_id,
                "evaluator_tg_id": evaluation_session.evaluator.t_id if evaluation_session.evaluator else None,
                "evaluated_at": datetime.now().isoformat(),
                "notes": None,
            }
        
        logger.info(f"[EXPORT] Экспорт завершен для session_id={session_id}")
        return result


@router.message(Command("export_evaluation"))
async def handle_export_evaluation(message: Message, state: FSMContext):
    """Обработчик команды экспорта оценок в JSON
    
    Использование:
    /export_evaluation - экспортировать все оценки за сегодня
    /export_evaluation 2025-11-19 - экспортировать все оценки за дату
    /export_evaluation 19.11.2025 - экспортировать все оценки за дату
    /export_evaluation 7 - экспортировать конкретную оценку с session_id=7
    """
    user_id = message.from_user.id
    
    logger.info(f"[EXPORT] Пользователь {user_id} запросил экспорт оценки")
    
    # Парсим аргументы
    args = message.text.split(maxsplit=1)
    target_date = None
    session_id = None
    
    if len(args) > 1:
        arg = args[1].strip()
        
        # Пытаемся распознать как session_id (число)
        if arg.isdigit():
            session_id = int(arg)
            logger.info(f"[EXPORT] Экспорт одной оценки session_id={session_id}")
        else:
            # Пытаемся распознать как дату
            try:
                # Пробуем разные форматы даты
                if "-" in arg:
                    target_date = datetime.strptime(arg, "%Y-%m-%d").date()
                elif "." in arg:
                    target_date = datetime.strptime(arg, "%d.%m.%Y").date()
                else:
                    await message.answer(
                        "❌ Неверный формат даты.\n\n"
                        "Используйте:\n"
                        "• /export_evaluation - все за сегодня\n"
                        "• /export_evaluation 2025-11-19\n"
                        "• /export_evaluation 19.11.2025\n"
                        "• /export_evaluation 7 - конкретная оценка"
                    )
                    return
                logger.info(f"[EXPORT] Экспорт всех оценок за дату {target_date}")
            except ValueError:
                await message.answer(
                    "❌ Неверный формат даты.\n\n"
                    "Используйте:\n"
                    "• /export_evaluation - все за сегодня\n"
                    "• /export_evaluation 2025-11-19\n"
                    "• /export_evaluation 19.11.2025\n"
                    "• /export_evaluation 7 - конкретная оценка"
                )
                return
    
    # Если ничего не указано - экспортируем за сегодня
    if not session_id and not target_date:
        target_date = datetime.now().date()
        logger.info(f"[EXPORT] Экспорт всех оценок за сегодня ({target_date})")
    
    # Если указан session_id - экспортируем одну оценку
    if session_id:
        evaluation_json = await export_evaluation_to_json(session_id)
        
        if not evaluation_json:
            await message.answer("❌ Ошибка экспорта: данные не найдены.")
            return
        
        # Сохраняем в файл
        filename = f"evaluation_{session_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        filepath = os.path.join("bot", "templates", "evaluations", filename)
        
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(evaluation_json, f, ensure_ascii=False, indent=2)
        
        # Отправляем файл пользователю
        with open(filepath, "rb") as f:
            file_content = f.read()
        
        await message.answer_document(
            BufferedInputFile(file_content, filename=filename),
            caption=(
                f"📄 <b>Экспорт оценки #{session_id}</b>\n\n"
                f"🏷 Лот: {evaluation_json.get('lot_label', 'N/A')}\n"
                f"📦 Товар: {evaluation_json.get('template', {}).get('title', 'N/A')}\n"
                f"💰 Итоговая цена: {evaluation_json.get('evaluator_data', {}).get('final_price_rub', 0):,.0f} ₽"
            ),
            parse_mode=ParseMode.HTML
        )
        
        logger.info(f"[EXPORT] Файл {filename} отправлен пользователю {user_id}")
        return
    
    # Если указана дата - экспортируем все оценки за эту дату
    if target_date:
        await message.answer(f"⏳ Начинаю экспорт оценок за {target_date.strftime('%d.%m.%Y')}...")
        
        # Находим все сессии за эту дату
        async with SessionLocal() as session:
            start_datetime = datetime.combine(target_date, datetime.min.time())
            end_datetime = datetime.combine(target_date, datetime.max.time())
            
            stmt = select(EvaluationSession).where(
                EvaluationSession.created_at >= start_datetime,
                EvaluationSession.created_at <= end_datetime
            )
            result = await session.execute(stmt)
            sessions = result.scalars().all()
        
        if not sessions:
            await message.answer(
                f"❌ Оценки за {target_date.strftime('%d.%m.%Y')} не найдены."
            )
            return
        
        logger.info(f"[EXPORT] Найдено {len(sessions)} оценок за {target_date}")
        
        # Создаем временную папку для экспорта
        import zipfile
        import tempfile
        
        temp_dir = tempfile.mkdtemp()
        exported_files = []
        exported_count = 0
        total_price = 0
        
        for eval_session in sessions:
            evaluation_json = await export_evaluation_to_json(eval_session.id)
            
            if evaluation_json:
                filename = f"evaluation_{eval_session.id}_{eval_session.lot_code}.json"
                filepath = os.path.join(temp_dir, filename)
                
                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump(evaluation_json, f, ensure_ascii=False, indent=2)
                
                exported_files.append(filepath)
                exported_count += 1
                
                # Подсчитываем итоговую цену
                final_price = evaluation_json.get('evaluator_data', {}).get('final_price_rub', 0)
                if final_price:
                    total_price += final_price
        
        if not exported_files:
            await message.answer(
                f"❌ Не удалось экспортировать оценки за {target_date.strftime('%d.%m.%Y')}.\n"
                f"Возможно, оценки не завершены."
            )
            return
        
        # Создаем ZIP архив
        zip_filename = f"evaluations_{target_date.strftime('%Y%m%d')}.zip"
        zip_filepath = os.path.join(temp_dir, zip_filename)
        
        with zipfile.ZipFile(zip_filepath, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for filepath in exported_files:
                zipf.write(filepath, os.path.basename(filepath))
        
        # Отправляем архив
        with open(zip_filepath, "rb") as f:
            zip_content = f.read()
        
        await message.answer_document(
            BufferedInputFile(zip_content, filename=zip_filename),
            caption=(
                f"📦 <b>Экспорт оценок за {target_date.strftime('%d.%m.%Y')}</b>\n\n"
                f"📊 Всего оценок: <b>{exported_count}</b>\n"
                f"💰 Общая сумма: <b>{total_price:,.0f} ₽</b>\n\n"
                f"Архив содержит {exported_count} JSON файл(ов)"
            ),
            parse_mode=ParseMode.HTML
        )
        
        # Удаляем временные файлы
        import shutil
        shutil.rmtree(temp_dir)
        
        logger.info(f"[EXPORT] Архив {zip_filename} с {exported_count} оценками отправлен пользователю {user_id}")


def register_evaluation_chat(dp):
    dp.include_router(router)


def _format_finish_message(lot_label: str, lot_code: str) -> str:
    return (
        "Оценка завершена.\n"
        f"{lot_label}\n"
        f"Код для восстановления: {lot_code}\n"
        f"Чтобы восстановить, отправьте команду «Восстановить оценку {lot_code}» или воспользуйтесь кнопкой ниже."
    )


def _build_restore_markup(session_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Восстановить оценку", callback_data=f"{RESTORE_CALLBACK_PREFIX}{session_id}")
    builder.adjust(1)
    return builder.as_markup()


def _build_restore_confirmation_markup(session_id: int, initiator_tg: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="Продолжить оценку",
        callback_data=f"{RESTORE_CONFIRM_CALLBACK_PREFIX}{session_id}:{initiator_tg}",
    )
    builder.adjust(1)
    return builder.as_markup()


def _build_resume_markup(session_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Восстановить общение", callback_data=f"{RESTORE_CALLBACK_PREFIX}{session_id}")
    builder.adjust(1)
    return builder.as_markup()


async def _notify_evaluation_started(
    bot,
    *,
    lot_label: str,
    lot_code: str,
    operator_tg: int | None,
    evaluator_tg: int | None,
    initiator_tg: int | None = None,
) -> None:
    text = _format_start_message(lot_label, lot_code)
    for chat_id in _unique_ordered(operator_tg, evaluator_tg):
        if chat_id == initiator_tg:
            continue
        await _safe_send_message(bot, chat_id, text)


async def _notify_evaluation_finished(
    bot,
    *,
    lot_label: str,
    lot_code: str,
    session_id: int,
    operator_tg: int | None,
    evaluator_tg: int | None,
    initiator_tg: int | None,
) -> None:
    text = _format_finish_message(lot_label, lot_code)
    markup = _build_restore_markup(session_id)
    for chat_id in _unique_ordered(operator_tg, evaluator_tg):
        if chat_id == initiator_tg:
            continue
        await _safe_send_message(bot, chat_id, text, reply_markup=markup)


def _format_start_message(lot_label: str, lot_code: str) -> str:
    return (
        "Оценка активирована.\n"
        f"{lot_label}\n"
        f"Код лота: {lot_code}\n"
        "Диалог открыт."
    )


async def _safe_send_message(
    bot,
    chat_id: int,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> bool:
    try:
        await bot.send_message(chat_id, text, reply_markup=reply_markup)
        return True
    except Exception as exc:  # pragma: no cover - логирование ошибок доставки
        logger.warning("Не удалось отправить сообщение пользователю %s: %s", chat_id, exc)
        return False


def _unique_ordered(*chat_ids: int | None) -> list[int]:
    seen: set[int] = set()
    ordered: list[int] = []
    for chat_id in chat_ids:
        if chat_id is None or chat_id in seen:
            continue
        seen.add(chat_id)
        ordered.append(chat_id)
    return ordered


async def _close_session_for_user(
    session_id: int,
    actor_tg_id: int,
) -> tuple[bool, str, InlineKeyboardMarkup | None, dict | None]:
    async with SessionLocal() as session:
        session.expire_on_commit = False
        user = await UserCRUD.fetch_user_by_tg_id(session, actor_tg_id)
        if user is None or user.role not in {"operator", "evaluator", "admin"}:
            return False, "Команда доступна только участникам оценки.", None, None

        session_record = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if session_record is None:
            return False, "Оценка с указанным номером не найдена.", None, None
        if session_record.status == EvaluationSessionCRUD.STATUS_CLOSED:
            return False, "Эта оценка уже завершена.", None, None

        if user.role in {"operator", "admin"} and session_record.operator_id != user.u_id:
            return False, "Вы не являетесь оператором этой оценки.", None, None
        if user.role == "evaluator" and session_record.evaluator_id != user.u_id:
            return False, "Вы не участвовали в этой оценке.", None, None

        operator = session_record.operator
        if operator is None and session_record.operator_id is not None:
            operator = await session_record.awaitable_attrs.operator
        evaluator = session_record.evaluator
        if evaluator is None and session_record.evaluator_id is not None:
            evaluator = await session_record.awaitable_attrs.evaluator

        operator_tg = operator.t_id if operator else None
        evaluator_tg = evaluator.t_id if evaluator else None
        lot_label = session_record.lot_label
        lot_code = session_record.lot_code

        await EvaluationMessageCRUD.create_message(
            session,
            session_record.id,
            "system",
            actor_tg_id,
            "system",
            f"{user.role} завершил оценку",
        )
        await EvaluationSessionCRUD.close_request(session, session_record)

        initiator_role = user.role
        if initiator_role in {"operator", "admin"}:
            markup = _build_restore_markup(session_record.id)
        else:
            markup = _build_resume_markup(session_record.id)
        actor_text = _format_finish_message(lot_label, lot_code)
        meta = {
            "lot_label": lot_label,
            "lot_code": lot_code,
            "session_id": session_record.id,
            "operator_tg": operator_tg,
            "evaluator_tg": evaluator_tg,
            "initiator_tg": actor_tg_id,
            "initiator_role": initiator_role,
        }
        paused_sessions = _load_paused_sessions(actor_tg_id)
        if session_record.id in paused_sessions:
            paused_sessions.discard(session_record.id)
            _save_paused_sessions(actor_tg_id, paused_sessions)
        for participant_tg in _unique_ordered(operator_tg, evaluator_tg):
            if participant_tg and participant_tg != actor_tg_id:
                counterpart_paused = _load_paused_sessions(participant_tg)
                if session_record.id in counterpart_paused:
                    counterpart_paused.discard(session_record.id)
                    _save_paused_sessions(participant_tg, counterpart_paused)
        return True, actor_text, markup, meta


async def _reopen_session(
    session_id: int,
    actor_tg_id: int,
) -> tuple[bool, str, InlineKeyboardMarkup | None, dict | None]:
    async with SessionLocal() as session:
        session.expire_on_commit = False
        user = await UserCRUD.fetch_user_by_tg_id(session, actor_tg_id)
        if user is None or user.role not in {"operator", "evaluator", "admin"}:
            return False, "Команда доступна только участникам оценки.", None, None

        session_record = await EvaluationSessionCRUD.get_request_by_id(session, session_id)
        if session_record is None:
            return False, "Оценка с указанным номером не найдена.", None, None

        is_operator = session_record.operator_id == user.u_id
        is_evaluator = session_record.evaluator_id == user.u_id

        if user.role == "operator" and not is_operator:
            return False, "Вы не являетесь оператором этой оценки.", None, None
        if user.role == "evaluator" and not is_evaluator:
            return False, "Вы не участвовали в этой оценке.", None, None
        if user.role not in {"admin", "operator", "evaluator"} or (not is_operator and not is_evaluator and user.role != "admin"):
            return False, _format_restore_not_participant(), None, None

        session_id_val = session_record.id
        lot_label = session_record.lot_label
        lot_code = session_record.lot_code

        operator = session_record.operator
        if operator is None and session_record.operator_id is not None:
            operator = await session_record.awaitable_attrs.operator
        evaluator = session_record.evaluator
        if evaluator is None and session_record.evaluator_id is not None:
            evaluator = await session_record.awaitable_attrs.evaluator

        operator_tg = operator.t_id if operator else None
        evaluator_tg = evaluator.t_id if evaluator else None

        if session_record.status == EvaluationSessionCRUD.STATUS_ACTIVE:
            return False, _format_restore_already_active(lot_label, lot_code), _build_resume_markup(session_id_val), None

        await EvaluationSessionCRUD.reopen_request(session, session_record)
        await EvaluationMessageCRUD.create_message(
            session,
            session_id_val,
            "system",
            actor_tg_id,
            "system",
            f"{user.role} восстановил оценку",
        )

        actor_text = _format_restore_reopen_message(lot_label, lot_code)
        meta = {
            "lot_label": lot_label,
            "lot_code": lot_code,
            "operator_tg": operator_tg,
            "evaluator_tg": evaluator_tg,
            "initiator_tg": actor_tg_id,
            "actor_role": user.role,
        }
        return True, actor_text, None, meta


async def _validate_restore(db_session, user, session_record) -> str | None:
    if session_record is None:
        return "Оценка с указанным номером не найдена."
    if session_record.status != EvaluationSessionCRUD.STATUS_CLOSED:
        return "Эта оценка ещё не завершена или уже активна."
    if session_record.operator is None or session_record.evaluator is None:
        return "Невозможно восстановить оценку без участников."

    if user.role in {"operator", "admin"}:
        if session_record.operator_id != user.u_id:
            return "Вы не являетесь оператором этой оценки."
    elif user.role == "evaluator":
        if session_record.evaluator_id != user.u_id:
            return "Вы не участвовали в этой оценке."
    return None


def _format_restore_requester_message(lot_label: str, lot_code: str, initiator_role: str) -> str:
    role_label = _role_to_label(initiator_role)
    return (
        "Запрос на восстановление отправлен.\n"
        f"{lot_label}\n"
        f"Код лота: {lot_code}\n"
        f"Ждём подтверждения второго участника.\n"
        f"Инициатор: {role_label}."
    )


def _format_restore_counterpart_prompt(lot_label: str, lot_code: str, initiator_role: str) -> str:
    role_label = _role_to_label(initiator_role)
    return (
        f"{role_label} просит восстановить оценку.\n"
        f"{lot_label}\n"
        f"Код лота: {lot_code}\n"
        "Готовы ли продолжить? Нажмите «Продолжить оценку», чтобы снова открыть диалог."
    )


def _format_restore_prompt_initiator(
    lot_label: str,
    lot_code: str,
    initiator_role: str,
    counterpart_notified: bool,
) -> str:
    role_label = _role_to_label(initiator_role)
    if counterpart_notified:
        return (
            f"{role_label} отправил запрос на восстановление оценки.\n"
            f"{lot_label}\n"
            f"Код лота: {lot_code}\n"
            "Ждём подтверждения второго участника. Диалог откроется после согласия."
        )
    return (
        f"{role_label} попытался восстановить оценку.\n"
        f"{lot_label}\n"
        f"Код лота: {lot_code}\n"
        "Не удалось отправить запрос второму участнику. "
        "Проверьте, что у него подключён бот, или восстановите диалог вручную кнопкой ниже."
    )


def _format_restore_prompt_counterpart(lot_label: str, lot_code: str, initiатор_role: str) -> str:
    role_label = _role_to_label(initiатор_role)
    return (
        f"{role_label} просит восстановить оценку.\n"
        f"{lot_label}\n"
        f"Код лота: {lot_code}\n"
        "Готовы ли продолжить? Нажмите «Продолжить оценку», чтобы снова открыть диалог."
    )


def _format_restore_reopen_message(lot_label: str, lot_code: str) -> str:
    return (
        "Оценка восстановлена. Диалог снова открыт.\n"
        f"{lot_label}\n"
        f"Код лота: {lot_code}"
    )


def _format_restore_already_active(lot_label: str, lot_code: str) -> str:
    return (
        "Оценка уже активна.\n"
        f"{lot_label}\n"
        f"Код лота: {lot_code}"
    )


def _format_restore_not_participant() -> str:
    return "Вы не являетесь участником этой оценки."


async def _send_restore_prompt(
    bot,
    session_id: int,
    lot_label: str,
    lot_code: str,
    *,
    initiator_role: str,
    initiator_tg: int,
    operator_tg: int | None,
    evaluator_tg: int | None,
) -> tuple[InlineKeyboardMarkup | None, bool]:
    if initiator_role in {"operator", "admin"}:
        counterpart_tg = evaluator_tg
    else:
        counterpart_tg = operator_tg

    confirmation_markup = _build_restore_confirmation_markup(session_id, initiator_tg)

    if counterpart_tg:
        counterpart_text = _format_restore_prompt_counterpart(lot_label, lot_code, initiator_role)
        delivered = await _safe_send_message(bot, counterpart_tg, counterpart_text, reply_markup=confirmation_markup)
        if delivered:
            logger.info(
                f"Restore second approval path triggered: lot={lot_code} counterpart={counterpart_tg}"
            )
            return None, True

    fallback_markup = _build_restore_markup(session_id)
    logger.info(
        f"Restore fallback to initiator prompt: lot={lot_code} initiator={initiator_tg}"
    )
    return fallback_markup, False


def _role_to_label(role: str) -> str:
    if role == "operator":
        return "Оператор"
    if role == "admin":
        return "Администратор"
    if role == "system":
        return "Система"
    return "Оценщик"


# ==================== Обработчики заполнения карточки товара ====================

@router.message(
    StateFilter(EvaluationSetupStates.filling_attribute),
    F.content_type == "text",
    F.chat.type == "private"
)
async def handle_attribute_input(message: Message, state: FSMContext):
    """Обработчик ввода значения атрибута"""
    user_id = message.from_user.id
    username = message.from_user.username or "без username"
    text_preview = message.text[:50] if message.text else 'None'
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) ввел текст для атрибута: '{text_preview}'")
    
    current_state = await state.get_state()
    logger.info(f"[FILL_ATTR] Текущее состояние пользователя {user_id}: {current_state}")
    
    if message.text in ALL_KEYBOARD:
        logger.warning(f"[USER_ACTION] Пользователь {user_id} отправил команду меню вместо значения атрибута: {message.text}")
        await state.clear()
        await message.answer("Я не понимаю вашего вопроса. Нажмите на кнопку ещё раз")
        return
    
    # Проверяем, что текст не пустой
    if not message.text or not message.text.strip():
        logger.warning(f"[USER_ACTION] Пользователь {user_id} отправил пустое сообщение")
        await message.answer("Пожалуйста, введите непустое значение.")
        return
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        logger.error(f"[USER_ACTION] Шаблон не найден для пользователя {user_id} при вводе атрибута")
        await message.answer("Ошибка: шаблон не найден. Начните заново.")
        await state.clear()
        return
    
    attr_name = data.get("current_filling_attribute")
    if not attr_name:
        logger.error(f"[USER_ACTION] Атрибут не определен для пользователя {user_id}")
        await message.answer("Ошибка: атрибут не определен.")
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(message, state, template)
        return
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} заполняет атрибут '{attr_name}' значением: '{message.text.strip()}'")
    
    # Находим атрибут для проверки обязательности
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    current_attr = None
    for attr in product_attributes:
        if attr.get("name") == attr_name:
            current_attr = attr
            break
    
    if not current_attr:
        await message.answer("Ошибка: атрибут не найден.")
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(message, state, template)
        return
    
    is_required = current_attr.get("is_required", False)
    
    # Проверяем обязательные поля
    if is_required and not message.text.strip():
        await message.answer(f"⚠️ Поле '{attr_name}' обязательно для заполнения. Введите значение.")
        return
    
    # Сохраняем значение атрибута
    filled_attributes = data.get("filled_attributes", {})
    filled_attributes[attr_name] = message.text.strip()
    await state.update_data(filled_attributes=filled_attributes)
    
    logger.info(f"[USER_ACTION] ✓ Атрибут '{attr_name}' сохранен пользователем {user_id} со значением: '{message.text.strip()}'")
    logger.info(f"[USER_ACTION] Всего заполнено атрибутов пользователем {user_id}: {len(filled_attributes)}")
    
    await message.answer(f"✓ Атрибут '{attr_name}' сохранен: {message.text.strip()}")
    
    # Возвращаемся к списку атрибутов - ВАЖНО: устанавливаем состояние filling_card
    await state.set_state(EvaluationSetupStates.filling_card)
    logger.info(f"[USER_ACTION] Состояние изменено на filling_card для пользователя {user_id}")
    await _show_attributes_list(message, state, template)


@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_attribute),
    F.data.startswith("skip_attr:"),
)
async def handle_skip_attribute(callback: CallbackQuery, state: FSMContext):
    """Обработчик пропуска атрибута"""
    try:
        attr_name = callback.data[len("skip_attr:"):]
    except (ValueError, TypeError):
        await callback.answer("Ошибка обработки.", show_alert=True)
        return
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    # Проверяем, не обязательный ли это атрибут
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    current_attr = None
    for attr in product_attributes:
        if attr.get("name") == attr_name:
            current_attr = attr
            break
    
    if current_attr and current_attr.get("is_required", False):
        await callback.answer("Нельзя пропустить обязательное поле!", show_alert=True)
        return
    
    # Пропускаем атрибут (не сохраняем значение)
    await callback.answer("Атрибут пропущен")
    
    # Возвращаемся к списку атрибутов
    await state.set_state(EvaluationSetupStates.filling_card)
    await _show_attributes_list(callback.message, state, template)


@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_card),
    F.data.startswith(FILL_ATTR_CALLBACK_PREFIX),
)
async def handle_fill_attribute(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора атрибута для заполнения"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    
    try:
        attr_name = callback.data[len(FILL_ATTR_CALLBACK_PREFIX):]
        logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) нажал кнопку заполнения атрибута: '{attr_name}'")
    except (ValueError, TypeError) as e:
        logger.error(f"[USER_ACTION] Ошибка парсинга callback от пользователя {user_id}: {e}, data={callback.data}")
        await callback.answer("Ошибка обработки.", show_alert=True)
        return
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        logger.error(f"[USER_ACTION] Шаблон не найден для пользователя {user_id}")
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    await callback.answer()
    
    # Используем bot для отправки сообщения, если callback.message недоступен
    if callback.message:
        await _prompt_fill_attribute(callback.message, state, template, attr_name)
    else:
        # Если message недоступен, отправляем через bot
        message = Message(
            message_id=0,
            date=datetime.now(),
            chat=callback.from_user,
            from_user=callback.from_user,
            content_type="text"
        )
        message.bot = callback.bot
        await _prompt_fill_attribute(message, state, template, attr_name)


@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_card),
    F.data.startswith(EDIT_ATTR_CALLBACK_PREFIX),
)
async def handle_edit_attribute(callback: CallbackQuery, state: FSMContext):
    """Обработчик редактирования заполненного атрибута"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    
    try:
        attr_name = callback.data[len(EDIT_ATTR_CALLBACK_PREFIX):]
        logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) нажал кнопку редактирования атрибута: '{attr_name}'")
    except (ValueError, TypeError) as e:
        logger.error(f"[USER_ACTION] Ошибка парсинга callback редактирования от пользователя {user_id}: {e}, data={callback.data}")
        await callback.answer("Ошибка обработки.", show_alert=True)
        return
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        logger.error(f"[USER_ACTION] Шаблон не найден для пользователя {user_id} при редактировании")
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    # Логируем текущее значение атрибута
    filled_attributes = data.get("filled_attributes", {})
    current_value = filled_attributes.get(attr_name, "")
    logger.info(f"[USER_ACTION] Пользователь {user_id} редактирует атрибут '{attr_name}' (текущее значение: '{current_value}')")
    
    await callback.answer()
    
    # Используем bot для отправки сообщения, если callback.message недоступен
    if callback.message:
        await _prompt_fill_attribute(callback.message, state, template, attr_name)
    else:
        # Если message недоступен, отправляем через bot
        message = Message(
            message_id=0,
            date=datetime.now(),
            chat=callback.from_user,
            from_user=callback.from_user,
            content_type="text"
        )
        message.bot = callback.bot
        await _prompt_fill_attribute(message, state, template, attr_name)


@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_card),
    F.data == AI_FILL_CALLBACK,
)
async def handle_ai_fill(callback: CallbackQuery, state: FSMContext):
    """Обработчик запуска AI-заполнения"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) нажал кнопку 'Заполнить с помощью AI'")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        logger.error(f"[USER_ACTION] Шаблон не найден для пользователя {user_id} при AI-заполнении")
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    filled_attributes = data.get("filled_attributes", {})
    
    # Формируем список атрибутов, которые нужно заполнить
    unfilled_attrs = []
    for attr in product_attributes:
        attr_name = attr.get("name", "")
        if attr_name not in filled_attributes or not filled_attributes[attr_name]:
            is_required = attr.get("is_required", False)
            unfilled_attrs.append(f"{attr_name}{' (обязательно)' if is_required else ''}")
    
    if not unfilled_attrs:
        logger.info(f"[USER_ACTION] Пользователь {user_id} попытался использовать AI, но все атрибуты уже заполнены")
        await callback.answer("Все атрибуты уже заполнены!", show_alert=True)
        return
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} запустил AI-заполнение для {len(unfilled_attrs)} атрибутов: {[a.split(' (')[0] for a in unfilled_attrs]}")
    
    await callback.answer()
    await state.set_state(EvaluationSetupStates.waiting_ai_photo)
    
    attrs_text = "\n".join([f"• {attr}" for attr in unfilled_attrs])
    await callback.message.answer(
        f"🤖 <b>AI-заполнение атрибутов</b>\n\n"
        f"Отправьте фото с характеристиками товара.\n\n"
        f"<b>Атрибуты для заполнения:</b>\n{attrs_text}\n\n"
        f"AI проанализирует фото и заполнит атрибуты автоматически.",
        parse_mode=ParseMode.HTML
    )


@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_card),
    F.data == DEEPSEEK_FILL_CALLBACK,
)
async def handle_deepseek_fill(callback: CallbackQuery, state: FSMContext):
    """Обработчик запуска DeepSeek-заполнения с OCR"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) нажал кнопку 'DeepSeek AI (OCR)'")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        logger.error(f"[USER_ACTION] Шаблон не найден для пользователя {user_id} при DeepSeek-заполнении")
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    filled_attributes = data.get("filled_attributes", {})
    
    # Формируем список атрибутов, которые нужно заполнить
    unfilled_attrs = []
    for attr in product_attributes:
        attr_name = attr.get("name", "")
        if attr_name not in filled_attributes or not filled_attributes[attr_name]:
            is_required = attr.get("is_required", False)
            unfilled_attrs.append(f"{attr_name}{' (обязательно)' if is_required else ''}")
    
    if not unfilled_attrs:
        logger.info(f"[USER_ACTION] Пользователь {user_id} попытался использовать DeepSeek, но все атрибуты уже заполнены")
        await callback.answer("Все атрибуты уже заполнены!", show_alert=True)
        return
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} запустил DeepSeek-заполнение для {len(unfilled_attrs)} атрибутов: {[a.split(' (')[0] for a in unfilled_attrs]}")
    
    await callback.answer()
    await state.set_state(EvaluationSetupStates.waiting_deepseek_photo)
    
    attrs_text = "\n".join([f"• {attr}" for attr in unfilled_attrs])
    await callback.message.answer(
        f"🧠 <b>DeepSeek AI с распознаванием текста (OCR)</b>\n\n"
        f"Отправьте фото с характеристиками товара.\n\n"
        f"<b>Атрибуты для заполнения:</b>\n{attrs_text}\n\n"
        f"💡 <b>Как это работает:</b>\n"
        f"1️⃣ Распознаем текст с фото (OCR)\n"
        f"2️⃣ DeepSeek AI анализирует текст\n"
        f"3️⃣ Автоматически заполняет атрибуты",
        parse_mode=ParseMode.HTML
    )


@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_attribute, EvaluationSetupStates.filling_card),
    F.data == "back_to_attributes_list",
)
async def handle_back_to_list(callback: CallbackQuery, state: FSMContext):
    """Обработчик возврата к списку атрибутов"""
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    await callback.answer()
    await state.set_state(EvaluationSetupStates.filling_card)
    await _show_attributes_list(callback.message, state, template)


@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_card),
    F.data == "finish_filling",
)
async def handle_finish_filling(callback: CallbackQuery, state: FSMContext):
    """Обработчик завершения заполнения"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) нажал кнопку 'Завершить заполнение'")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        logger.error(f"[USER_ACTION] Шаблон не найден для пользователя {user_id} при завершении заполнения")
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    filled_attributes = data.get("filled_attributes", {})
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} завершает заполнение. Заполнено атрибутов: {len(filled_attributes)}")
    
    # Проверяем обязательные поля
    missing_required = _check_required_fields(template, filled_attributes)
    if missing_required:
        logger.warning(f"[USER_ACTION] Пользователь {user_id} попытался завершить, но не заполнены обязательные поля: {missing_required}")
        await callback.answer(
            f"Не заполнены обязательные поля: {', '.join(missing_required)}",
            show_alert=True
        )
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(callback.message, state, template)
        return
    
    logger.info(f"[USER_ACTION] ✓ Пользователь {user_id} успешно завершил заполнение всех обязательных атрибутов")
    
    await callback.answer()
    await _show_card_summary(callback.message, state, template)


@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_card),
    F.data == "send_to_evaluator",
)
async def handle_send_to_evaluator(callback: CallbackQuery, state: FSMContext):
    """Обработчик отправки оценки оценщику"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    logger.info(f"[EVALUATION] Пользователь {user_id} (@{username}) нажал 'Отправить оценщику'")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        logger.error(f"[EVALUATION] Шаблон не найден для пользователя {user_id}")
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    filled_attributes = data.get("filled_attributes", {})
    logger.info(f"[EVALUATION] Атрибутов заполнено: {len(filled_attributes)}")
    
    # Проверяем обязательные поля еще раз
    missing_required = _check_required_fields(template, filled_attributes)
    if missing_required:
        await callback.answer(
            f"Не заполнены обязательные поля: {', '.join(missing_required)}",
            show_alert=True
        )
        await _show_card_summary(callback.message, state, template)
        return
    
    # Обновляем evaluation_data с заполненными атрибутами и дефектами
    evaluation_id = data.get("selected_evaluation_id")
    evaluation_file_path = Path(data.get("evaluation_file_path", ""))
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    
    if evaluation_file_path.exists():
        evaluation_data = EvaluationHandler.load_evaluation(evaluation_id)
        if evaluation_data:
            # Сохраняем заполненные атрибуты в evaluation_data
            evaluation_data["device"]["attributes"] = filled_attributes
            # Сохраняем дефекты
            evaluation_data["device"]["defects"] = filled_defect_tabs
            # Сохраняем обновленные данные
            with open(evaluation_file_path, 'w', encoding='utf-8') as f:
                json.dump(evaluation_data, f, ensure_ascii=False, indent=2)
    
    # Теперь отправляем оценщику
    basic_info = template.get("basic_info", {})
    template_title = basic_info.get("title", "Без названия")
    
    logger.info(f"[EVALUATION] Шаблон: {template_title}, evaluation_id: {evaluation_id}")
    logger.info(f"[EVALUATION] Дефектов заполнено: {len(filled_defect_tabs)}")
    
    await callback.message.edit_text(
        f"✅ Карточка товара заполнена и отправлена оценщику.\n\n"
        f"Шаблон: {template_title}\n"
        f"Оценка ID: {evaluation_id}"
    )
    await callback.answer()
    
    logger.info(f"[EVALUATION] Вызываю _finalize_evaluation_setup для пользователя {user_id}")
    
    # Создаем запрос на оценку и отправляем оценщику
    try:
        await _finalize_evaluation_setup(
            callback.message,
            state,
            model_id=None,
            custom_item_name=template_title,
            template_data=template,
            filled_attributes=filled_attributes,
            filled_defect_tabs=filled_defect_tabs,
        )
        logger.info(f"[EVALUATION] Запрос на оценку успешно создан для пользователя {user_id}")
    except Exception as e:
        logger.error(f"[EVALUATION] Ошибка при создании запроса на оценку: {e}", exc_info=True)
        await callback.message.answer(f"❌ Ошибка при отправке оценщику: {e}")


@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_card),
    F.data == "back_to_editing",
)
async def handle_back_to_editing(callback: CallbackQuery, state: FSMContext):
    """Обработчик возврата к редактированию карточки"""
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    await callback.answer()
    await state.set_state(EvaluationSetupStates.filling_card)
    await _show_attributes_list(callback.message, state, template)


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_defect_tab),
    F.data.startswith(DEFECT_TAB_CALLBACK_PREFIX),
)
async def handle_defect_tab_choice(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора вкладки дефектов"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    
    tab_id = callback.data[len(DEFECT_TAB_CALLBACK_PREFIX):]
    logger.info(f"[DEFECTS] Пользователь {user_id} (@{username}) выбрал вкладку дефектов: {tab_id}")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    # Находим выбранную вкладку
    defect_tabs = template.get("defect_tabs", [])
    selected_tab = None
    for tab in defect_tabs:
        if tab.get('tab_id') == tab_id:
            selected_tab = tab
            break
    
    if not selected_tab:
        await callback.answer("Ошибка: вкладка не найдена.", show_alert=True)
        return
    
    await callback.answer()
    
    # Показываем критерии из этой вкладки
    await _show_defect_criteria(callback.message, state, template, selected_tab)


@router.callback_query(
    StateFilter(EvaluationSetupStates.viewing_criteria_list),
    F.data.startswith(DEFECT_CRITERION_CALLBACK_PREFIX),
)
async def handle_criterion_choice(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора критерия для оценки"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    
    # Парсим callback_data: tab_index:criterion_index
    try:
        parts = callback.data[len(DEFECT_CRITERION_CALLBACK_PREFIX):].split(':')
        tab_index = int(parts[0])
        criterion_index = int(parts[1])
    except (IndexError, ValueError) as e:
        logger.error(f"[DEFECTS] Ошибка парсинга callback_data: {e}, data={callback.data}")
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    logger.info(f"[DEFECTS] Пользователь {user_id} (@{username}) выбрал критерий [tab={tab_index}, criterion={criterion_index}]")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    # Находим вкладку по индексу
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    if tab_index >= len(sorted_tabs):
        logger.error(f"[DEFECTS] Индекс вкладки {tab_index} вне диапазона")
        await callback.answer("Ошибка: вкладка не найдена.", show_alert=True)
        return
    
    selected_tab = sorted_tabs[tab_index]
    
    # Находим критерий по индексу
    items = selected_tab.get('items', [])
    sorted_items = sorted(items, key=lambda x: x.get('sort_order', 0))
    
    if criterion_index >= len(sorted_items):
        logger.error(f"[DEFECTS] Индекс критерия {criterion_index} вне диапазона")
        await callback.answer("Ошибка: критерий не найден.", show_alert=True)
        return
    
    criterion = sorted_items[criterion_index]
    
    await callback.answer()
    await _show_criterion_options(callback.message, state, template, selected_tab, criterion, tab_index, criterion_index)


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_defect_tab),
    F.data == "finish_defects",
)
async def handle_finish_defects(callback: CallbackQuery, state: FSMContext):
    """Обработчик завершения оценки дефектов"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    logger.info(f"[DEFECTS] Пользователь {user_id} (@{username}) завершил оценку дефектов")
    
    data = await state.get_data()
    template = data.get("template_data")
    is_additional_defects = data.get("is_additional_defects", False)
    
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    await callback.answer()
    
    # Если это дополнительные дефекты от оператора
    if is_additional_defects:
        session_id = data.get("session_id")
        filled_defect_tabs = data.get("filled_defect_tabs", {})
        
        # Отправляем новые дефекты оценщику на дооценку
        await _send_additional_defects_to_evaluator(callback.message, session_id, template, filled_defect_tabs)
        await state.clear()
    else:
        # Обычный поток - показываем итоговую сводку
        await _show_final_summary(callback.message, state, template)


@router.callback_query(
    F.data == "back_to_defects",
)
async def handle_back_to_defects(callback: CallbackQuery, state: FSMContext):
    """Обработчик возврата к дефектам"""
    user_id = callback.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} возвращается к дефектам")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    await callback.answer()
    await _show_defect_tabs(callback.message, state, template)


@router.callback_query(
    F.data == "back_to_tabs",
)
async def handle_back_to_tabs(callback: CallbackQuery, state: FSMContext):
    """Обработчик возврата к списку вкладок"""
    user_id = callback.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} возвращается к списку вкладок")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    await callback.answer()
    await _show_defect_tabs(callback.message, state, template)


@router.callback_query(
    StateFilter(EvaluationSetupStates.choosing_criterion_option),
    F.data.startswith(DEFECT_OPTION_CALLBACK_PREFIX),
)
async def handle_defect_option_choice(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора опции дефекта"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    
    # Парсим callback_data: tab_index:criterion_index:option_index
    try:
        parts = callback.data[len(DEFECT_OPTION_CALLBACK_PREFIX):].split(':')
        tab_index = int(parts[0])
        criterion_index = int(parts[1])
        option_index = int(parts[2])
    except (IndexError, ValueError) as e:
        logger.error(f"[DEFECTS] Ошибка парсинга callback_data: {e}, data={callback.data}")
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    logger.info(f"[DEFECTS] Пользователь {user_id} (@{username}) выбрал опцию [tab={tab_index}, criterion={criterion_index}, option={option_index}]")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    # Находим вкладку по индексу
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    if tab_index >= len(sorted_tabs):
        logger.error(f"[DEFECTS] Индекс вкладки {tab_index} вне диапазона")
        await callback.answer("Ошибка: вкладка не найдена.", show_alert=True)
        return
    
    selected_tab = sorted_tabs[tab_index]
    tab_id = selected_tab.get('tab_id')
    tab_name = selected_tab.get('tab_name', 'Без названия')
    
    # Находим критерий по индексу
    items = selected_tab.get('items', [])
    sorted_items = sorted(items, key=lambda x: x.get('sort_order', 0))
    
    if criterion_index >= len(sorted_items):
        logger.error(f"[DEFECTS] Индекс критерия {criterion_index} вне диапазона")
        await callback.answer("Ошибка: критерий не найден.", show_alert=True)
        return
    
    criterion = sorted_items[criterion_index]
    criterion_id = criterion.get('item_id')
    criterion_title = criterion.get('title', 'Без названия')
    criterion_requires_photo = criterion.get('requires_photo', False)
    
    # Находим опцию по индексу
    options = criterion.get('options', [])
    if option_index >= len(options):
        logger.error(f"[DEFECTS] Индекс опции {option_index} вне диапазона")
        await callback.answer("Ошибка: опция не найдена.", show_alert=True)
        return
    
    selected_option = options[option_index]
    option_id = selected_option.get('option_id')
    option_label = selected_option.get('label', 'Без названия')
    option_requires_photo = selected_option.get('requires_photo', False)
    
    # Сохраняем выбранную опцию (используем UUID для хранения)
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    if tab_id not in filled_defect_tabs:
        filled_defect_tabs[tab_id] = {}
    
    # Сохраняем и опцию и ее данные для дальнейшего использования
    if "defect_details" not in filled_defect_tabs[tab_id]:
        filled_defect_tabs[tab_id]["defect_details"] = {}
    
    filled_defect_tabs[tab_id][criterion_id] = option_id
    filled_defect_tabs[tab_id]["defect_details"][criterion_id] = {
        "option_id": option_id,
        "label": option_label,
        "criterion_title": criterion_title,
        "photo_urls": []  # Список фотографий (до 10 штук)
    }
    
    await state.update_data(
        filled_defect_tabs=filled_defect_tabs,
        pending_defect_tab_id=tab_id,
        pending_defect_criterion_id=criterion_id
    )
    
    logger.info(f"[DEFECTS] Сохранена опция '{option_label}' для критерия '{criterion_title}' вкладки '{tab_name}'")
    
    await callback.answer("✓ Выбор сохранен")
    
    # Проверяем, требуется ли обязательное фото
    requires_mandatory_photo = option_requires_photo or criterion_requires_photo
    
    if requires_mandatory_photo:
        # Обязательное фото - не даем продолжить без фото
        logger.info(f"[DEFECTS] Требуется обязательное фото для критерия '{criterion_title}'")
        builder = InlineKeyboardBuilder()
        builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
        builder.adjust(1)
        
        await state.set_state(EvaluationSetupStates.waiting_defect_photo)
        await callback.message.answer(
            f"📷 <b>Обязательно</b> приложите фото для дефекта:\n\n"
            f"<b>{criterion_title}</b>: {option_label}",
            reply_markup=builder.as_markup(),
            parse_mode=ParseMode.HTML
        )
    else:
        # Опциональное фото - предлагаем приложить или продолжить
        logger.info(f"[DEFECTS] Опциональное фото для критерия '{criterion_title}'")
        builder = InlineKeyboardBuilder()
        builder.button(text="📷 Приложить фото", callback_data=ATTACH_PHOTO_CALLBACK)
        builder.button(text="⏭️ Продолжить без фото", callback_data=f"back_to_criteria:{tab_index}")
        builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
        builder.adjust(1)
        
        await state.set_state(EvaluationSetupStates.waiting_optional_photo)
        await callback.message.answer(
            f"✅ Выбор сохранен: <b>{criterion_title}</b> - {option_label}\n\n"
            f"Вы можете приложить фото дефекта или продолжить без него.",
            reply_markup=builder.as_markup(),
            parse_mode=ParseMode.HTML
        )


@router.callback_query(
    StateFilter(EvaluationSetupStates.waiting_optional_photo),
    F.data == ATTACH_PHOTO_CALLBACK,
)
async def handle_attach_photo_button(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Приложить фото' (переводит в режим ожидания фото)"""
    user_id = callback.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} нажал 'Приложить фото'")
    
    await callback.answer()
    await state.set_state(EvaluationSetupStates.waiting_optional_photo)
    
    data = await state.get_data()
    tab_index = data.get("current_defect_tab_index", 0)
    
    builder = InlineKeyboardBuilder()
    builder.button(text="⏭️ Пропустить", callback_data=f"back_to_criteria:{tab_index}")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await callback.message.answer(
        "📷 Отправьте фото дефекта:",
        reply_markup=builder.as_markup()
    )


@router.callback_query(
    F.data.startswith("back_to_criteria:"),
)
async def handle_back_to_criteria(callback: CallbackQuery, state: FSMContext):
    """Обработчик возврата к списку критериев"""
    user_id = callback.from_user.id
    
    try:
        tab_index = int(callback.data.split(':')[1])
    except (IndexError, ValueError):
        logger.error(f"[DEFECTS] Ошибка парсинга tab_index из callback: {callback.data}")
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    logger.info(f"[DEFECTS] Пользователь {user_id} возвращается к списку критериев (tab={tab_index})")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    # Находим вкладку по индексу
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    if tab_index >= len(sorted_tabs):
        logger.error(f"[DEFECTS] Индекс вкладки {tab_index} вне диапазона")
        await callback.answer("Ошибка: вкладка не найдена.", show_alert=True)
        return
    
    selected_tab = sorted_tabs[tab_index]
    
    await callback.answer()
    await _show_defect_criteria(callback.message, state, template, selected_tab)


@router.callback_query(
    StateFilter(EvaluationSetupStates.viewing_criteria_list),
    F.data.startswith("finish_tab:"),
)
async def handle_finish_tab(callback: CallbackQuery, state: FSMContext):
    """Обработчик завершения оценки вкладки"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    
    try:
        tab_index = int(callback.data.split(':')[1])
    except (IndexError, ValueError):
        logger.error(f"[DEFECTS] Ошибка парсинга tab_index из callback: {callback.data}")
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    logger.info(f"[DEFECTS] Пользователь {user_id} (@{username}) завершил оценку вкладки (tab={tab_index})")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    # Находим вкладку по индексу
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    if tab_index >= len(sorted_tabs):
        logger.error(f"[DEFECTS] Индекс вкладки {tab_index} вне диапазона")
        await callback.answer("Ошибка: вкладка не найдена.", show_alert=True)
        return
    
    selected_tab = sorted_tabs[tab_index]
    tab_name = selected_tab.get('tab_name', 'Без названия')
    
    await callback.answer()
    await callback.message.answer(f"✅ Вкладка '{tab_name}' завершена!")
    await _show_defect_tabs(callback.message, state, template)


@router.message(
    StateFilter(EvaluationSetupStates.waiting_defect_photo),
    F.content_type == "photo",
)
async def handle_defect_photo_mandatory(message: Message, state: FSMContext, bot: Bot):
    """Обработчик обязательного фото дефекта"""
    user_id = message.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} отправил обязательное фото дефекта")
    
    data = await state.get_data()
    tab_id = data.get("pending_defect_tab_id")
    criterion_id = data.get("pending_defect_criterion_id")
    tab_index = data.get("current_defect_tab_index", 0)
    
    if not tab_id or not criterion_id:
        logger.error(f"[DEFECTS] Не найдены pending_defect_tab_id или pending_defect_criterion_id")
        await message.answer("Ошибка: данные не найдены. Попробуйте снова.")
        return
    
    # Получаем file_id самой большой фотографии
    photo = message.photo[-1]
    file_id = photo.file_id
    
    # Сохраняем file_id в defect_details
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    if tab_id in filled_defect_tabs and "defect_details" in filled_defect_tabs[tab_id]:
        if criterion_id in filled_defect_tabs[tab_id]["defect_details"]:
            # Получаем текущий список фотографий
            photo_urls = filled_defect_tabs[tab_id]["defect_details"][criterion_id].get("photo_urls", [])
            
            # Проверяем лимит (максимум 10 фото)
            if len(photo_urls) >= 10:
                await message.answer("⚠️ Достигнут лимит в 10 фотографий для этого дефекта.")
                return
            
            # Добавляем новое фото
            photo_urls.append(file_id)
            filled_defect_tabs[tab_id]["defect_details"][criterion_id]["photo_urls"] = photo_urls
            
            photo_count = len(photo_urls)
            logger.info(f"[DEFECTS] Сохранено фото {photo_count}/10 для критерия {criterion_id} (file_id={file_id})")
    
    await state.update_data(filled_defect_tabs=filled_defect_tabs)
    
    # Проверяем количество загруженных фото
    photo_count = len(filled_defect_tabs[tab_id]["defect_details"][criterion_id].get("photo_urls", []))
    
    # Предлагаем загрузить еще или завершить
    builder = InlineKeyboardBuilder()
    
    if photo_count < 10:
        builder.button(text="📷 Загрузить еще фото", callback_data="add_more_defect_photos")
    
    builder.button(text="✅ Готово", callback_data="finish_defect_photos")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await message.answer(
        f"✅ Фото {photo_count}/10 сохранено!\n\n"
        f"Вы можете загрузить еще фото или продолжить.",
        reply_markup=builder.as_markup()
    )


@router.message(
    StateFilter(EvaluationSetupStates.waiting_optional_photo),
    F.content_type == "photo",
)
async def handle_defect_photo_optional(message: Message, state: FSMContext, bot: Bot):
    """Обработчик опционального фото дефекта"""
    user_id = message.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} отправил опциональное фото дефекта")
    
    data = await state.get_data()
    tab_id = data.get("pending_defect_tab_id")
    criterion_id = data.get("pending_defect_criterion_id")
    tab_index = data.get("current_defect_tab_index", 0)
    
    if not tab_id or not criterion_id:
        logger.error(f"[DEFECTS] Не найдены pending_defect_tab_id или pending_defect_criterion_id")
        await message.answer("Ошибка: данные не найдены. Попробуйте снова.")
        return
    
    # Получаем file_id самой большой фотографии
    photo = message.photo[-1]
    file_id = photo.file_id
    
    # Сохраняем file_id в defect_details
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    if tab_id in filled_defect_tabs and "defect_details" in filled_defect_tabs[tab_id]:
        if criterion_id in filled_defect_tabs[tab_id]["defect_details"]:
            # Получаем текущий список фотографий
            photo_urls = filled_defect_tabs[tab_id]["defect_details"][criterion_id].get("photo_urls", [])
            
            # Проверяем лимит (максимум 10 фото)
            if len(photo_urls) >= 10:
                await message.answer("⚠️ Достигнут лимит в 10 фотографий для этого дефекта.")
                return
            
            # Добавляем новое фото
            photo_urls.append(file_id)
            filled_defect_tabs[tab_id]["defect_details"][criterion_id]["photo_urls"] = photo_urls
            
            photo_count = len(photo_urls)
            logger.info(f"[DEFECTS] Сохранено фото {photo_count}/10 для критерия {criterion_id} (file_id={file_id})")
    
    await state.update_data(filled_defect_tabs=filled_defect_tabs)
    
    # Проверяем количество загруженных фото
    photo_count = len(filled_defect_tabs[tab_id]["defect_details"][criterion_id].get("photo_urls", []))
    
    # Предлагаем загрузить еще или завершить
    builder = InlineKeyboardBuilder()
    
    if photo_count < 10:
        builder.button(text="📷 Загрузить еще фото", callback_data="add_more_defect_photos")
    
    builder.button(text="✅ Готово", callback_data="finish_defect_photos")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await message.answer(
        f"✅ Фото {photo_count}/10 сохранено!\n\n"
        f"Вы можете загрузить еще фото или продолжить.",
        reply_markup=builder.as_markup()
    )


@router.callback_query(
    StateFilter(EvaluationSetupStates.waiting_defect_photo, EvaluationSetupStates.waiting_optional_photo),
    F.data == "add_more_defect_photos",
)
async def handle_add_more_defect_photos(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Загрузить еще фото'"""
    user_id = callback.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} хочет загрузить еще фото")
    
    await callback.answer("📷 Отправьте фото")
    # Остаемся в том же состоянии, ждем следующее фото


@router.callback_query(
    StateFilter(EvaluationSetupStates.waiting_defect_photo, EvaluationSetupStates.waiting_optional_photo),
    F.data == "finish_defect_photos",
)
async def handle_finish_defect_photos(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Готово' - завершает загрузку фото"""
    user_id = callback.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} завершил загрузку фото дефектов")
    
    data = await state.get_data()
    tab_index = data.get("current_defect_tab_index", 0)
    template = data.get("template_data")
    
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    if tab_index >= len(sorted_tabs):
        await callback.answer("Ошибка: вкладка не найдена.", show_alert=True)
        return
    
    selected_tab = sorted_tabs[tab_index]
    
    await callback.answer("✅ Фото сохранены")
    await _show_defect_criteria(callback.message, state, template, selected_tab)


@router.callback_query(
    StateFilter(EvaluationSetupStates.viewing_criteria_list),
    F.data == ADD_CUSTOM_DEFECT_CALLBACK,
)
async def handle_add_custom_defect(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Добавить свой дефект'"""
    user_id = callback.from_user.id
    username = callback.from_user.username or "без username"
    logger.info(f"[DEFECTS] Пользователь {user_id} (@{username}) хочет добавить свой дефект")
    
    data = await state.get_data()
    tab_index = data.get("current_defect_tab_index", 0)
    
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Назад к критериям", callback_data=f"back_to_criteria:{tab_index}")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await state.set_state(EvaluationSetupStates.waiting_custom_defect_description)
    await callback.answer()
    await callback.message.answer(
        "✍️ Опишите дефект, который вы хотите добавить:",
        reply_markup=builder.as_markup()
    )


@router.message(
    StateFilter(EvaluationSetupStates.waiting_custom_defect_description),
    F.content_type == "text",
)
async def handle_custom_defect_description(message: Message, state: FSMContext):
    """Обработчик описания пользовательского дефекта"""
    user_id = message.from_user.id
    description = message.text.strip()
    
    if not description:
        await message.answer("Описание не может быть пустым. Попробуйте снова.")
        return
    
    logger.info(f"[DEFECTS] Пользователь {user_id} добавил свой дефект: '{description[:50]}...'")
    
    data = await state.get_data()
    tab_id = data.get("current_defect_tab_id")
    tab_index = data.get("current_defect_tab_index", 0)
    
    if not tab_id:
        logger.error(f"[DEFECTS] Не найден current_defect_tab_id")
        await message.answer("Ошибка: данные не найдены. Попробуйте снова.")
        return
    
    # Создаем уникальный ID для пользовательского дефекта
    import uuid
    custom_criterion_id = f"custom_{uuid.uuid4().hex[:8]}"
    
    # Сохраняем пользовательский дефект
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    if tab_id not in filled_defect_tabs:
        filled_defect_tabs[tab_id] = {}
    
    if "defect_details" not in filled_defect_tabs[tab_id]:
        filled_defect_tabs[tab_id]["defect_details"] = {}
    
    # Сохраняем пользовательский дефект с пометкой "custom"
    filled_defect_tabs[tab_id][custom_criterion_id] = "custom"
    filled_defect_tabs[tab_id]["defect_details"][custom_criterion_id] = {
        "option_id": "custom",
        "label": description,
        "criterion_title": "Пользовательский дефект",
        "photo_urls": [],
        "is_custom": True
    }
    
    await state.update_data(
        filled_defect_tabs=filled_defect_tabs,
        pending_defect_tab_id=tab_id,
        pending_defect_criterion_id=custom_criterion_id
    )
    
    # Предлагаем приложить фото
    builder = InlineKeyboardBuilder()
    builder.button(text="📷 Приложить фото", callback_data="attach_custom_photo")
    builder.button(text="⏭️ Продолжить без фото", callback_data=f"back_to_criteria:{tab_index}")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await state.set_state(EvaluationSetupStates.waiting_custom_defect_photo)
    await message.answer(
        f"✅ Дефект добавлен: <b>{description}</b>\n\n"
        f"Вы можете приложить фото дефекта или продолжить без него.",
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )


@router.callback_query(
    StateFilter(EvaluationSetupStates.waiting_custom_defect_photo),
    F.data == "attach_custom_photo",
)
async def handle_attach_custom_photo_button(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Приложить фото' для пользовательского дефекта"""
    user_id = callback.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} хочет приложить фото к своему дефекту")
    
    await callback.answer()
    
    data = await state.get_data()
    tab_index = data.get("current_defect_tab_index", 0)
    
    builder = InlineKeyboardBuilder()
    builder.button(text="⏭️ Пропустить", callback_data=f"back_to_criteria:{tab_index}")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await state.set_state(EvaluationSetupStates.waiting_custom_defect_photo)
    await callback.message.answer(
        "📷 Отправьте фото дефекта:",
        reply_markup=builder.as_markup()
    )


@router.message(
    StateFilter(EvaluationSetupStates.waiting_custom_defect_photo),
    F.content_type == "photo",
)
async def handle_custom_defect_photo(message: Message, state: FSMContext, bot: Bot):
    """Обработчик фото для пользовательского дефекта"""
    user_id = message.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} отправил фото для своего дефекта")
    
    data = await state.get_data()
    tab_id = data.get("pending_defect_tab_id")
    criterion_id = data.get("pending_defect_criterion_id")
    tab_index = data.get("current_defect_tab_index", 0)
    
    if not tab_id or not criterion_id:
        logger.error(f"[DEFECTS] Не найдены pending_defect_tab_id или pending_defect_criterion_id")
        await message.answer("Ошибка: данные не найдены. Попробуйте снова.")
        return
    
    # Получаем file_id самой большой фотографии
    photo = message.photo[-1]
    file_id = photo.file_id
    
    # Сохраняем file_id в defect_details
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    if tab_id in filled_defect_tabs and "defect_details" in filled_defect_tabs[tab_id]:
        if criterion_id in filled_defect_tabs[tab_id]["defect_details"]:
            # Получаем текущий список фотографий
            photo_urls = filled_defect_tabs[tab_id]["defect_details"][criterion_id].get("photo_urls", [])
            
            # Проверяем лимит (максимум 10 фото)
            if len(photo_urls) >= 10:
                await message.answer("⚠️ Достигнут лимит в 10 фотографий для этого дефекта.")
                return
            
            # Добавляем новое фото
            photo_urls.append(file_id)
            filled_defect_tabs[tab_id]["defect_details"][criterion_id]["photo_urls"] = photo_urls
            
            photo_count = len(photo_urls)
            logger.info(f"[DEFECTS] Сохранено фото {photo_count}/10 для пользовательского дефекта {criterion_id} (file_id={file_id})")
    
    await state.update_data(filled_defect_tabs=filled_defect_tabs)
    
    # Проверяем количество загруженных фото
    photo_count = len(filled_defect_tabs[tab_id]["defect_details"][criterion_id].get("photo_urls", []))
    
    # Предлагаем загрузить еще или завершить
    builder = InlineKeyboardBuilder()
    
    if photo_count < 10:
        builder.button(text="📷 Загрузить еще фото", callback_data="add_more_custom_defect_photos")
    
    builder.button(text="✅ Готово", callback_data="finish_custom_defect_photos")
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await message.answer(
        f"✅ Фото {photo_count}/10 сохранено!\n\n"
        f"Вы можете загрузить еще фото или продолжить.",
        reply_markup=builder.as_markup()
    )


@router.callback_query(
    StateFilter(EvaluationSetupStates.waiting_custom_defect_photo),
    F.data == "add_more_custom_defect_photos",
)
async def handle_add_more_custom_defect_photos(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Загрузить еще фото' для пользовательского дефекта"""
    user_id = callback.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} хочет загрузить еще фото для пользовательского дефекта")
    
    await callback.answer("📷 Отправьте фото")
    # Остаемся в том же состоянии, ждем следующее фото


@router.callback_query(
    StateFilter(EvaluationSetupStates.waiting_custom_defect_photo),
    F.data == "finish_custom_defect_photos",
)
async def handle_finish_custom_defect_photos(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Готово' для пользовательского дефекта"""
    user_id = callback.from_user.id
    logger.info(f"[DEFECTS] Пользователь {user_id} завершил загрузку фото для пользовательского дефекта")
    
    data = await state.get_data()
    tab_index = data.get("current_defect_tab_index", 0)
    template = data.get("template_data")
    
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    
    if tab_index >= len(sorted_tabs):
        await callback.answer("Ошибка: вкладка не найдена.", show_alert=True)
        return
    
    selected_tab = sorted_tabs[tab_index]
    
    await callback.answer("✅ Фото сохранены")
    await _show_defect_criteria(callback.message, state, template, selected_tab)


@router.message(
    StateFilter(EvaluationSetupStates.waiting_ai_photo),
    F.content_type == "photo",
)
async def handle_ai_photo(message: Message, state: FSMContext):
    """Обработчик фото для AI-заполнения атрибутов"""
    user_id = message.from_user.id
    username = message.from_user.username or "без username"
    
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) отправил фото для AI-заполнения атрибутов")
    
    processing_msg = await message.answer("🔄 Обрабатываю фото с помощью AI...")
    
    try:
        data = await state.get_data()
        template = data.get("template_data")
        if not template:
            logger.error(f"[USER_ACTION] Шаблон не найден для пользователя {user_id} при обработке AI-фото")
            await processing_msg.edit_text("Ошибка: шаблон не найден.")
            await state.clear()
            return
        
        basic_info = template.get("basic_info", {})
        product_attributes = basic_info.get("product_attributes", [])
        filled_attributes = data.get("filled_attributes", {})
        
        # Формируем список атрибутов для заполнения
        attrs_to_fill = []
        for attr in product_attributes:
            attr_name = attr.get("name", "")
            if attr_name not in filled_attributes or not filled_attributes[attr_name]:
                is_required = attr.get("is_required", False)
                attrs_to_fill.append({
                    "name": attr_name,
                    "required": is_required
                })
        
        if not attrs_to_fill:
            await processing_msg.edit_text("Все атрибуты уже заполнены!")
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        # Получаем фото
        photo = message.photo[-1]
        file_info = await message.bot.get_file(photo.file_id)
        
        if not file_info.file_path:
            await processing_msg.edit_text("❌ Ошибка: не удалось получить путь к файлу.")
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        # Скачиваем фото
        file_url = f"https://api.telegram.org/file/bot{message.bot.token}/{file_info.file_path}"
        async with aiohttp.ClientSession() as session:
            async with session.get(file_url) as response:
                if response.status != 200:
                    await processing_msg.edit_text("❌ Ошибка: не удалось скачать файл.")
                    await state.set_state(EvaluationSetupStates.filling_card)
                    await _show_attributes_list(message, state, template)
                    return
                photo_data = await response.read()
        
        # Конвертируем в base64
        photo_base64 = base64.b64encode(photo_data).decode('utf-8')
        
        # Получаем API ключ Perplexity
        api_key = getattr(Env, 'PERPLEXITY_API_KEY', None)
        if not api_key:
            await processing_msg.edit_text("❌ Ошибка: API ключ Perplexity не настроен. Обратитесь к администратору.")
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        if not api_key.startswith('sk-'):
            api_key = f"sk-{api_key}"
        
        # Формируем промпт для Perplexity
        attrs_list = "\n".join([f"- {attr['name']}{' (обязательно)' if attr['required'] else ''}" for attr in attrs_to_fill])
        prompt = f"""Проанализируй фото товара и заполни следующие атрибуты. Верни ответ ТОЛЬКО в формате JSON, без дополнительного текста.

Атрибуты для заполнения:
{attrs_list}

Формат ответа (JSON):
{{
  "attributes": {{
    "название_атрибута": "значение",
    ...
  }}
}}

Если какой-то атрибут невозможно определить по фото, верни null для него."""
        
        # Отправляем в Perplexity API
        perplexity_url = "https://api.artemox.com/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "sonar-pro",  # Модель Perplexity с поддержкой изображений
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": prompt
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{photo_base64}"
                            }
                        }
                    ]
                }
            ],
            "stream": False
        }
        
        # Логируем запрос к AI
        logger.info(f"[AI_FILL] Отправляю запрос в Perplexity API для пользователя {user_id}, модель: {payload['model']}")
        logger.info(f"[AI_QUERY] USER_ID={user_id} | MODEL=perplexity/{payload['model']} | ATTRS_COUNT={len(attrs_to_fill)}")
        logger.info(f"[AI_QUERY_PROMPT] USER_ID={user_id} | PROMPT: {prompt[:500]}...")
        
        # Отправляем запрос
        async with aiohttp.ClientSession() as session:
            async with session.post(
                perplexity_url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=120)
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"[AI_FILL] Ошибка Perplexity API для пользователя {user_id}, статус: {response.status}, ответ: {error_text[:500]}")
                    await processing_msg.edit_text(f"❌ Ошибка Perplexity API {response.status}: {error_text[:200]}")
                    await state.set_state(EvaluationSetupStates.filling_card)
                    await _show_attributes_list(message, state, template)
                    return
                
                result = await response.json()
        
        logger.info(f"[AI_FILL] Получен ответ от Perplexity API для пользователя {user_id}")
        
        # Получаем ответ
        if "choices" in result and len(result["choices"]) > 0:
            ai_response = result["choices"][0].get("message", {}).get("content", "")
            logger.info(f"[AI_FILL] AI вернул ответ длиной {len(ai_response)} символов")
            # Логируем полный ответ AI для аудита
            logger.info(f"[AI_RESPONSE] USER_ID={user_id} | MODEL=perplexity/{payload['model']} | RESPONSE_LENGTH={len(ai_response)}")
            logger.info(f"[AI_RESPONSE_FULL] USER_ID={user_id} | RESPONSE: {ai_response}")
        else:
            ai_response = str(result)
            logger.warning(f"[AI_FILL] Неожиданный формат ответа от API: {ai_response[:200]}")
            logger.warning(f"[AI_RESPONSE_ERROR] USER_ID={user_id} | UNEXPECTED_FORMAT: {ai_response[:500]}")
        
        # Парсим JSON из ответа
        ai_filled_attrs = {}
        try:
            # Пытаемся найти JSON в ответе
            json_match = re.search(r'\{[^{}]*"attributes"[^{}]*\{[^{}]*\}[^{}]*\}', ai_response, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
                parsed = json.loads(json_str)
                ai_filled_attrs = parsed.get("attributes", {})
            else:
                # Пробуем распарсить весь ответ как JSON
                parsed = json.loads(ai_response)
                ai_filled_attrs = parsed.get("attributes", {})
        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"Ошибка парсинга JSON от Perplexity: {e}, ответ: {ai_response[:500]}")
            # Логируем ошибку парсинга для аудита
            logger.error(f"[AI_PARSE_ERROR] USER_ID={user_id} | MODEL=perplexity/{payload['model']} | ERROR={str(e)}")
            logger.error(f"[AI_PARSE_ERROR_RESPONSE] USER_ID={user_id} | RESPONSE: {ai_response}")
            await processing_msg.edit_text(
                f"⚠️ Не удалось распарсить ответ AI. Попробуйте еще раз или заполните атрибуты вручную.\n\n"
                f"Ответ AI: {ai_response[:500]}"
            )
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        # Обновляем заполненные атрибуты
        updated_attrs = {}
        for attr in attrs_to_fill:
            attr_name = attr["name"]
            if attr_name in ai_filled_attrs and ai_filled_attrs[attr_name] is not None:
                updated_attrs[attr_name] = str(ai_filled_attrs[attr_name])
        
        if not updated_attrs:
            logger.warning(f"[USER_ACTION] AI не смог определить значения атрибутов по фото для пользователя {user_id}")
            await processing_msg.edit_text(
                "⚠️ AI не смог определить значения атрибутов по фото. Попробуйте еще раз или заполните вручную."
            )
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        logger.info(f"[USER_ACTION] AI заполнил {len(updated_attrs)} атрибутов для пользователя {user_id}: {list(updated_attrs.keys())}")
        
        # Логируем результат заполнения для аудита
        logger.info(f"[AI_FILL_RESULT] USER_ID={user_id} | MODEL=perplexity/{payload['model']} | FILLED_ATTRS={len(updated_attrs)}")
        for attr_name, attr_value in updated_attrs.items():
            logger.info(f"[AI_FILL_ATTR] USER_ID={user_id} | ATTR='{attr_name}' | VALUE='{attr_value}'")
        
        # Сохраняем заполненные атрибуты
        filled_attributes = data.get("filled_attributes", {})
        filled_attributes.update(updated_attrs)
        await state.update_data(filled_attributes=filled_attributes)
        
        logger.info(f"[USER_ACTION] Всего заполнено атрибутов пользователем {user_id} после AI: {len(filled_attributes)}")
        
        # Формируем сообщение с результатами
        result_lines = ["✅ <b>AI заполнил следующие атрибуты:</b>\n"]
        for attr_name, value in updated_attrs.items():
            result_lines.append(f"• <b>{attr_name}</b>: {value}")
        
        # Строим клавиатуру для редактирования
        builder = InlineKeyboardBuilder()
        for attr_name in updated_attrs.keys():
            builder.button(text=f"✏️ Изменить: {attr_name}", callback_data=f"{EDIT_ATTR_CALLBACK_PREFIX}{attr_name}")
        builder.button(text="⬅️ Вернуться к списку", callback_data="back_to_attributes_list")
        builder.adjust(1)
        
        await processing_msg.edit_text(
            "\n".join(result_lines),
            reply_markup=builder.as_markup(),
            parse_mode=ParseMode.HTML
        )
        
        await state.set_state(EvaluationSetupStates.filling_card)
        # Показываем обновленный список
        await _show_attributes_list(message, state, template)
        
    except Exception as e:
        logger.exception(f"[USER_ACTION] Ошибка при AI-заполнении для пользователя {user_id}: {e}")
        await processing_msg.edit_text(f"❌ Произошла ошибка при обработке фото: {str(e)}")
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(message, state, template)


@router.message(StateFilter(EvaluationSetupStates.waiting_ai_photo))
async def handle_ai_photo_cancel(message: Message, state: FSMContext):
    """Обработчик отмены AI-заполнения (если отправлено не фото)"""
    user_id = message.from_user.id
    username = message.from_user.username or "без username"
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) отменил AI-заполнение (не фото или команда)")
    
    if message.text and message.text.strip().lower() in {"отмена", "cancel"}:
        data = await state.get_data()
        template = data.get("template_data")
        if template:
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
        else:
            await state.clear()
            await message.answer("Отменено.")
    else:
        await message.answer("Пожалуйста, отправьте фото или напишите 'Отмена' для возврата к списку атрибутов.")


async def _recognize_text_from_image(photo_data: bytes) -> str:
    """Распознает текст с изображения с помощью OCR"""
    try:
        # Загружаем изображение из байтов
        image = Image.open(io.BytesIO(photo_data))
        
        # Конвертируем в RGB, если необходимо
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # Пробуем EasyOCR (работает без установки Tesseract)
        try:
            import easyocr
            
            logger.info("[OCR] Используем EasyOCR для распознавания текста")
            
            # Создаем reader для русского и английского
            # Запускаем в executor, так как easyocr синхронный
            loop = asyncio.get_event_loop()
            
            def ocr_with_easyocr():
                reader = easyocr.Reader(['ru', 'en'], gpu=False)
                # Конвертируем PIL Image в numpy array
                import numpy as np
                img_array = np.array(image)
                results = reader.readtext(img_array, detail=0)  # detail=0 возвращает только текст
                return ' '.join(results)
            
            recognized_text = await loop.run_in_executor(None, ocr_with_easyocr)
            
            # Очищаем текст от лишних пробелов
            recognized_text = ' '.join(recognized_text.split())
            
            logger.info(f"[OCR] EasyOCR распознал {len(recognized_text)} символов")
            return recognized_text if recognized_text else ""
            
        except ImportError:
            logger.warning("[OCR] EasyOCR не установлен, пробуем Tesseract")
            
            # Fallback на Tesseract если EasyOCR не установлен
            try:
                import pytesseract
                
                loop = asyncio.get_event_loop()
                recognized_text = await loop.run_in_executor(
                    None,
                    pytesseract.image_to_string,
                    image,
                    'rus+eng'
                )
                
                recognized_text = ' '.join(recognized_text.split())
                logger.info(f"[OCR] Tesseract распознал {len(recognized_text)} символов")
                return recognized_text if recognized_text else ""
                
            except (ImportError, Exception) as e:
                logger.error(f"[OCR] Tesseract также недоступен: {e}")
                return ""
    
    except Exception as e:
        logger.error(f"[OCR] Ошибка распознавания текста: {e}")
        return ""


@router.message(
    StateFilter(EvaluationSetupStates.waiting_deepseek_photo),
    F.content_type == "photo",
)
async def handle_deepseek_photo(message: Message, state: FSMContext):
    """Обработчик фото для DeepSeek-заполнения с OCR"""
    processing_msg = await message.answer("🔄 Обрабатываю фото с помощью DeepSeek AI...")
    user_id = message.from_user.id
    username = message.from_user.username or "без username"
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) отправил фото для DeepSeek-заполнения")
    
    try:
        data = await state.get_data()
        template = data.get("template_data")
        if not template:
            logger.error(f"[DEEPSEEK_FILL] Шаблон не найден для пользователя {user_id}")
            await processing_msg.edit_text("Ошибка: шаблон не найден.")
            await state.set_state(EvaluationSetupStates.filling_card)
            return
        
        basic_info = template.get("basic_info", {})
        product_attributes = basic_info.get("product_attributes", [])
        filled_attributes = data.get("filled_attributes", {})
        
        # Формируем список атрибутов для заполнения
        attrs_to_fill = []
        for attr in product_attributes:
            attr_name = attr.get("name", "")
            if attr_name not in filled_attributes or not filled_attributes[attr_name]:
                is_required = attr.get("is_required", False)
                attrs_to_fill.append({
                    "name": attr_name,
                    "required": is_required
                })
        
        if not attrs_to_fill:
            logger.info(f"[DEEPSEEK_FILL] Все атрибуты уже заполнены для пользователя {user_id}")
            await processing_msg.edit_text("Все атрибуты уже заполнены!")
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        # Получаем фото
        photo = message.photo[-1]
        file_info = await message.bot.get_file(photo.file_id)
        
        if not file_info.file_path:
            logger.error(f"[DEEPSEEK_FILL] Не удалось получить путь к файлу для пользователя {user_id}")
            await processing_msg.edit_text("❌ Ошибка: не удалось получить путь к файлу.")
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        # Скачиваем фото
        file_url = f"https://api.telegram.org/file/bot{message.bot.token}/{file_info.file_path}"
        async with aiohttp.ClientSession() as session:
            async with session.get(file_url) as response:
                if response.status != 200:
                    logger.error(f"[DEEPSEEK_FILL] Не удалось скачать файл для пользователя {user_id}, статус: {response.status}")
                    await processing_msg.edit_text("❌ Ошибка: не удалось скачать файл.")
                    await state.set_state(EvaluationSetupStates.filling_card)
                    await _show_attributes_list(message, state, template)
                    return
                photo_data = await response.read()
        
        # Распознаем текст с помощью OCR
        await processing_msg.edit_text("🔍 Распознаю текст на изображении...")
        logger.info(f"[DEEPSEEK_FILL] Запускаю OCR для пользователя {user_id}")
        recognized_text = await _recognize_text_from_image(photo_data)
        
        if not recognized_text:
            logger.warning(f"[DEEPSEEK_FILL] OCR не смог распознать текст для пользователя {user_id}")
            await processing_msg.edit_text(
                "⚠️ Не удалось распознать текст на изображении. Попробуйте:\n"
                "• Сфотографировать более четко\n"
                "• Убрать блики и тени\n"
                "• Использовать фото с большим разрешением"
            )
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        logger.info(f"[DEEPSEEK_FILL] OCR распознал {len(recognized_text)} символов для пользователя {user_id}")
        
        # Логируем распознанный текст для аудита
        logger.info(f"[OCR_RESULT] USER_ID={user_id} | TEXT_LENGTH={len(recognized_text)}")
        logger.info(f"[OCR_TEXT_FULL] USER_ID={user_id} | TEXT: {recognized_text}")
        
        # Получаем API ключ DeepSeek
        api_key = getattr(Env, 'DEEPSEEK_API_KEY', None)
        if not api_key:
            logger.error(f"[DEEPSEEK_FILL] API ключ DeepSeek не настроен для пользователя {user_id}")
            await processing_msg.edit_text("❌ Ошибка: API ключ DeepSeek не настроен. Обратитесь к администратору.")
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        # Формируем промпт для DeepSeek
        attrs_list = "\n".join([f"- {attr['name']}{' (обязательно)' if attr['required'] else ''}" for attr in attrs_to_fill])
        prompt = f"""Проанализируй распознанный текст с фото товара и заполни следующие атрибуты. Верни ответ ТОЛЬКО в формате JSON, без дополнительного текста.

Атрибуты для заполнения:
{attrs_list}

Распознанный текст с фото:
{recognized_text}

Формат ответа (JSON):
{{
  "attributes": {{
    "название_атрибута": "значение",
    ...
  }}
}}

Если какой-то атрибут невозможно определить из текста, верни null для него."""
        
        # Отправляем в DeepSeek API
        await processing_msg.edit_text("🤖 Отправляю данные в DeepSeek API...")
        deepseek_url = "https://api.deepseek.com/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {
                    "role": "system",
                    "content": "Ты AI ассистент для заполнения характеристик товаров. Анализируй текст и возвращай ТОЛЬКО JSON без дополнительных комментариев."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "stream": False
        }
        
        # Логируем запрос к DeepSeek AI для аудита
        logger.info(f"[DEEPSEEK_FILL] Отправляю запрос в DeepSeek API для пользователя {user_id}")
        logger.info(f"[AI_QUERY] USER_ID={user_id} | MODEL=deepseek/deepseek-chat | ATTRS_COUNT={len(attrs_to_fill)} | OCR_LENGTH={len(recognized_text)}")
        logger.info(f"[AI_QUERY_PROMPT] USER_ID={user_id} | PROMPT: {prompt[:500]}...")
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                deepseek_url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=120)
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"[DEEPSEEK_FILL] Ошибка DeepSeek API для пользователя {user_id}, статус: {response.status}, ответ: {error_text[:500]}")
                    await processing_msg.edit_text(f"❌ Ошибка DeepSeek API {response.status}: {error_text[:200]}")
                    await state.set_state(EvaluationSetupStates.filling_card)
                    await _show_attributes_list(message, state, template)
                    return
                
                result = await response.json()
        
        logger.info(f"[DEEPSEEK_FILL] Получен ответ от DeepSeek API для пользователя {user_id}")
        
        # Получаем ответ
        if "choices" in result and len(result["choices"]) > 0:
            ai_response = result["choices"][0].get("message", {}).get("content", "")
            logger.info(f"[DEEPSEEK_FILL] DeepSeek вернул ответ длиной {len(ai_response)} символов")
            # Логируем полный ответ DeepSeek для аудита
            logger.info(f"[AI_RESPONSE] USER_ID={user_id} | MODEL=deepseek/deepseek-chat | RESPONSE_LENGTH={len(ai_response)}")
            logger.info(f"[AI_RESPONSE_FULL] USER_ID={user_id} | RESPONSE: {ai_response}")
        else:
            ai_response = str(result)
            logger.warning(f"[DEEPSEEK_FILL] Неожиданный формат ответа от DeepSeek: {ai_response[:200]}")
            logger.warning(f"[AI_RESPONSE_ERROR] USER_ID={user_id} | UNEXPECTED_FORMAT: {ai_response[:500]}")
        
        # Парсим JSON из ответа
        ai_filled_attrs = {}
        try:
            # Пытаемся найти JSON в ответе
            json_match = re.search(r'\{[^{}]*"attributes"[^{}]*\{[^{}]*\}[^{}]*\}', ai_response, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
                parsed = json.loads(json_str)
                ai_filled_attrs = parsed.get("attributes", {})
            else:
                # Пробуем распарсить весь ответ как JSON
                parsed = json.loads(ai_response)
                ai_filled_attrs = parsed.get("attributes", {})
            logger.info(f"[DEEPSEEK_FILL] Успешно распарсен JSON от DeepSeek для пользователя {user_id}")
        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"[DEEPSEEK_FILL] Ошибка парсинга JSON от DeepSeek для пользователя {user_id}: {e}, ответ: {ai_response[:500]}")
            # Логируем ошибку парсинга для аудита
            logger.error(f"[AI_PARSE_ERROR] USER_ID={user_id} | MODEL=deepseek/deepseek-chat | ERROR={str(e)}")
            logger.error(f"[AI_PARSE_ERROR_RESPONSE] USER_ID={user_id} | RESPONSE: {ai_response}")
            logger.error(f"[AI_PARSE_ERROR_OCR_TEXT] USER_ID={user_id} | OCR_TEXT: {recognized_text}")
            await processing_msg.edit_text(
                f"⚠️ Не удалось распарсить ответ DeepSeek. Попробуйте еще раз или заполните атрибуты вручную.\n\n"
                f"Распознанный текст: {recognized_text[:200]}...\n\n"
                f"Ответ AI: {ai_response[:300]}"
            )
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        # Обновляем заполненные атрибуты
        updated_attrs = {}
        for attr in attrs_to_fill:
            attr_name = attr["name"]
            if attr_name in ai_filled_attrs and ai_filled_attrs[attr_name] is not None:
                updated_attrs[attr_name] = str(ai_filled_attrs[attr_name])
        
        if not updated_attrs:
            logger.warning(f"[DEEPSEEK_FILL] DeepSeek не смог определить значения атрибутов для пользователя {user_id}")
            await processing_msg.edit_text(
                f"⚠️ DeepSeek не смог определить значения атрибутов из текста.\n\n"
                f"Распознанный текст: {recognized_text[:300]}...\n\n"
                f"Попробуйте еще раз или заполните вручную."
            )
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
            return
        
        logger.info(f"[DEEPSEEK_FILL] DeepSeek заполнил {len(updated_attrs)} атрибутов для пользователя {user_id}: {list(updated_attrs.keys())}")
        
        # Логируем результат заполнения для аудита
        logger.info(f"[AI_FILL_RESULT] USER_ID={user_id} | MODEL=deepseek/deepseek-chat | FILLED_ATTRS={len(updated_attrs)}")
        for attr_name, attr_value in updated_attrs.items():
            logger.info(f"[AI_FILL_ATTR] USER_ID={user_id} | ATTR='{attr_name}' | VALUE='{attr_value}'")
        
        # Сохраняем заполненные атрибуты
        filled_attributes = data.get("filled_attributes", {})
        filled_attributes.update(updated_attrs)
        await state.update_data(filled_attributes=filled_attributes)
        
        logger.info(f"[DEEPSEEK_FILL] Всего заполнено атрибутов пользователем {user_id} после DeepSeek: {len(filled_attributes)}")
        
        # Формируем сообщение с результатами
        result_lines = ["✅ <b>DeepSeek AI заполнил следующие атрибуты:</b>\n"]
        for attr_name, value in updated_attrs.items():
            result_lines.append(f"• <b>{attr_name}</b>: {value}")
        
        result_lines.append(f"\n📝 <b>Распознанный текст:</b>\n{recognized_text[:200]}{'...' if len(recognized_text) > 200 else ''}")
        
        # Строим клавиатуру для редактирования
        builder = InlineKeyboardBuilder()
        for attr_name in updated_attrs.keys():
            builder.button(text=f"✏️ Изменить: {attr_name}", callback_data=f"{EDIT_ATTR_CALLBACK_PREFIX}{attr_name}")
        builder.button(text="⬅️ Вернуться к списку", callback_data="back_to_attributes_list")
        builder.adjust(1)
        
        await processing_msg.edit_text(
            "\n".join(result_lines),
            reply_markup=builder.as_markup(),
            parse_mode=ParseMode.HTML
        )
        
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(message, state, template)
        
    except Exception as e:
        logger.exception(f"[DEEPSEEK_FILL] Ошибка при DeepSeek-заполнении для пользователя {user_id}: {e}")
        await processing_msg.edit_text(f"❌ Произошла ошибка при обработке фото: {str(e)}")
        await state.set_state(EvaluationSetupStates.filling_card)
        await _show_attributes_list(message, state, template)


@router.message(StateFilter(EvaluationSetupStates.waiting_deepseek_photo))
async def handle_deepseek_photo_cancel(message: Message, state: FSMContext):
    """Обработчик отмены DeepSeek-заполнения (если отправлено не фото)"""
    user_id = message.from_user.id
    username = message.from_user.username or "без username"
    logger.info(f"[USER_ACTION] Пользователь {user_id} (@{username}) отменил DeepSeek-заполнение (не фото или команда)")
    
    if message.text and message.text.strip().lower() in {"отмена", "cancel"}:
        data = await state.get_data()
        template = data.get("template_data")
        if template:
            await state.set_state(EvaluationSetupStates.filling_card)
            await _show_attributes_list(message, state, template)
        else:
            await state.clear()
            await message.answer("Отменено.")
    else:
        await message.answer("Пожалуйста, отправьте фото или напишите 'Отмена' для возврата к списку атрибутов.")
