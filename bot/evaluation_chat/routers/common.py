import json
import uuid
import hashlib
import re
from datetime import datetime, timedelta

from aiogram import Router
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.settings import TIMEZONE, CALL_CMD_VIEW_HISTORY
from bot.database.crud.evaluation_crud import EvaluationSessionCRUD
from bot.utils.cache import get_cache

cache = get_cache()

# Constants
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

# Helper Functions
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
    except Exception:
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

def _role_to_label(role: str) -> str:
    mapping = {
        "operator": "Оператор",
        "evaluator": "Оценщик",
        "admin": "Админ",
        "system": "Система",
    }
    return mapping.get(role, role)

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

def _path_to_category_path(path: list[dict]) -> str:
    """Преобразует путь из списка словарей в строку category_path"""
    if not path:
        return ""
    parts = [p.get("name", "") for p in path if p.get("name")]
    return "/".join(parts)

def _format_path_text(path: list[dict]) -> str:
    parts = [entry["name"] for entry in path if entry.get("name")]
    return " / ".join(parts) if parts else "Не выбрано"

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
    return None

# States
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
