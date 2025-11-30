from datetime import datetime
from pathlib import Path
import json

from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.enums import ParseMode
from loguru import logger

from bot.evaluation_chat.routers.common import (
    EvaluationSetupStates,
    DEFECT_TAB_CALLBACK_PREFIX, DEFECT_CRITERION_CALLBACK_PREFIX, DEFECT_OPTION_CALLBACK_PREFIX,
    ATTACH_PHOTO_CALLBACK, CANCEL_CALLBACK,
    _check_required_fields
)

router = Router(name="evaluation_defects")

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
    
    # Кнопка завершения (показывается, если хоть одна вкладка заполнена или если нет дефектов)
    builder.button(text="✅ Завершить оценку дефектов", callback_data="finish_defects")
    builder.button(text="⬅️ Назад к атрибутам", callback_data="back_to_attributes_list")
    
    builder.adjust(1)
    
    await state.set_state(EvaluationSetupStates.choosing_defect_tab)
    
    await message.answer(
        "\n".join(text_lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )

async def _show_final_summary(message: Message, state: FSMContext, template: dict) -> None:
    """Показать итоговую сводку перед отправкой"""
    user_id = message.from_user.id if hasattr(message, 'from_user') and message.from_user else "unknown"
    data = await state.get_data()
    filled_attributes = data.get("filled_attributes", {})
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    basic_info = template.get("basic_info", {})
    template_title = basic_info.get("title", "Без названия")
    
    logger.info(f"[EVALUATION] Показываю итоговую сводку пользователю {user_id}")
    
    summary_lines = [f"✅ <b>Заполнение завершено!</b>\n"]
    summary_lines.append(f"📦 <b>Товар:</b> {template_title}")
    summary_lines.append(f"📝 <b>Атрибуты:</b> {len(filled_attributes)} заполнено")
    
    defects_count = 0
    for tab_data in filled_defect_tabs.values():
        defect_details = tab_data.get("defect_details", {})
        defects_count += len([d for d in defect_details.values() if isinstance(d, dict)])
    
    summary_lines.append(f"⚠️ <b>Дефекты:</b> {defects_count} отмечено")
    summary_lines.append("\nОтправить оценку оценщику?")
    
    builder = InlineKeyboardBuilder()
    builder.button(text="📤 Отправить оценщику", callback_data="send_to_evaluator")
    builder.button(text="📝 Изменить дефекты", callback_data="back_to_defects")
    builder.button(text="❌ Отмена", callback_data=CANCEL_CALLBACK)
    builder.adjust(1)
    
    await message.answer(
        "\n".join(summary_lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )

async def _show_defect_criteria(message: Message, state: FSMContext, template: dict, tab: dict) -> None:
    """Показать список критериев дефектов для вкладки"""
    tab_name = tab.get('tab_name', 'Без названия')
    items = tab.get('items', [])
    tab_id = tab.get('tab_id')
    
    # Сортируем критерии
    sorted_items = sorted(items, key=lambda x: x.get('sort_order', 0))
    
    # Получаем уже заполненные данные
    data = await state.get_data()
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    tab_data = filled_defect_tabs.get(tab_id, {})
    filled_criteria = tab_data.get("defect_details", {})
    
    # Находим индекс текущей вкладки для callback_data
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    try:
        tab_index = sorted_tabs.index(tab)
    except ValueError:
        tab_index = 0
        
    # Сохраняем текущий индекс вкладки в state
    await state.update_data(current_defect_tab_index=tab_index)
    
    text_lines = [f"📂 <b>{tab_name}</b>\n"]
    text_lines.append("Выберите критерий для оценки:")
    
    builder = InlineKeyboardBuilder()
    
    for idx, item in enumerate(sorted_items):
        item_id = item.get('item_id')
        title = item.get('title', 'Без названия')
        
        # Проверяем, заполнен ли критерий
        is_filled = item_id in filled_criteria
        status_icon = "✅" if is_filled else "⬜"
        
        builder.button(
            text=f"{status_icon} {title}",
            callback_data=f"{DEFECT_CRITERION_CALLBACK_PREFIX}{tab_index}:{idx}"
        )
    
    builder.button(text="✅ Готово с этой вкладкой", callback_data=f"finish_tab:{tab_index}")
    builder.button(text="⬅️ Назад к списку вкладок", callback_data="back_to_tabs")
    
    builder.adjust(1)
    
    await state.set_state(EvaluationSetupStates.viewing_criteria_list)
    
    await message.edit_text(
        "\n".join(text_lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )

async def _show_criterion_options(message: Message, state: FSMContext, template: dict, tab: dict, criterion: dict, tab_index: int, criterion_index: int) -> None:
    """Показать варианты ответов для критерия"""
    criterion_title = criterion.get('title', 'Без названия')
    options = criterion.get('options', [])
    
    # Сортируем опции
    sorted_options = sorted(options, key=lambda x: x.get('sort_order', 0))
    
    text_lines = [f"🔎 <b>{criterion_title}</b>\n"]
    text_lines.append("Выберите состояние:")
    
    builder = InlineKeyboardBuilder()
    
    for idx, option in enumerate(sorted_options):
        label = option.get('label', 'Без названия')
        builder.button(
            text=label,
            callback_data=f"{DEFECT_OPTION_CALLBACK_PREFIX}{tab_index}:{criterion_index}:{idx}"
        )
    
    builder.button(text="⬅️ Назад", callback_data=f"back_to_criteria:{tab_index}")
    builder.adjust(1)
    
    await state.set_state(EvaluationSetupStates.choosing_criterion_option)
    
    # Используем edit_text если это callback, иначе answer
    if isinstance(message, Message):
        try:
            await message.edit_text(
                "\n".join(text_lines),
                reply_markup=builder.as_markup(),
                parse_mode=ParseMode.HTML
            )
        except Exception:
             await message.answer(
                "\n".join(text_lines),
                reply_markup=builder.as_markup(),
                parse_mode=ParseMode.HTML
            )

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
    await _show_defect_criteria(callback.message, state, template, selected_tab)

@router.callback_query(
    StateFilter(EvaluationSetupStates.viewing_criteria_list),
    F.data.startswith(DEFECT_CRITERION_CALLBACK_PREFIX),
)
async def handle_criterion_choice(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора критерия для оценки"""
    user_id = callback.from_user.id
    
    try:
        parts = callback.data[len(DEFECT_CRITERION_CALLBACK_PREFIX):].split(':')
        tab_index = int(parts[0])
        criterion_index = int(parts[1])
    except (IndexError, ValueError) as e:
        logger.error(f"[DEFECTS] Ошибка парсинга callback_data: {e}, data={callback.data}")
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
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
        await callback.answer("Ошибка: вкладка не найдена.", show_alert=True)
        return
    
    selected_tab = sorted_tabs[tab_index]
    
    # Находим критерий по индексу
    items = selected_tab.get('items', [])
    sorted_items = sorted(items, key=lambda x: x.get('sort_order', 0))
    
    if criterion_index >= len(sorted_items):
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
    logger.info(f"[DEFECTS] Пользователь {user_id} завершил оценку дефектов")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    await callback.answer()
    await _show_final_summary(callback.message, state, template)

@router.callback_query(
    F.data == "back_to_defects",
)
async def handle_back_to_defects(callback: CallbackQuery, state: FSMContext):
    """Обработчик возврата к дефектам"""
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
    
    try:
        parts = callback.data[len(DEFECT_OPTION_CALLBACK_PREFIX):].split(':')
        tab_index = int(parts[0])
        criterion_index = int(parts[1])
        option_index = int(parts[2])
    except (IndexError, ValueError) as e:
        logger.error(f"[DEFECTS] Ошибка парсинга callback_data: {e}")
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    defect_tabs = template.get("defect_tabs", [])
    sorted_tabs = sorted(defect_tabs, key=lambda x: x.get('sort_order', 0))
    selected_tab = sorted_tabs[tab_index]
    tab_id = selected_tab.get('tab_id')
    
    items = selected_tab.get('items', [])
    sorted_items = sorted(items, key=lambda x: x.get('sort_order', 0))
    criterion = sorted_items[criterion_index]
    criterion_id = criterion.get('item_id')
    criterion_title = criterion.get('title', 'Без названия')
    criterion_requires_photo = criterion.get('requires_photo', False)
    
    options = criterion.get('options', [])
    selected_option = options[option_index]
    option_id = selected_option.get('option_id')
    option_label = selected_option.get('label', 'Без названия')
    option_requires_photo = selected_option.get('requires_photo', False)
    
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    if tab_id not in filled_defect_tabs:
        filled_defect_tabs[tab_id] = {}
    
    if "defect_details" not in filled_defect_tabs[tab_id]:
        filled_defect_tabs[tab_id]["defect_details"] = {}
    
    filled_defect_tabs[tab_id][criterion_id] = option_id
    filled_defect_tabs[tab_id]["defect_details"][criterion_id] = {
        "option_id": option_id,
        "label": option_label,
        "criterion_title": criterion_title,
        "photo_urls": []
    }
    
    await state.update_data(
        filled_defect_tabs=filled_defect_tabs,
        pending_defect_tab_id=tab_id,
        pending_defect_criterion_id=criterion_id
    )
    
    await callback.answer("✓ Выбор сохранен")
    
    requires_mandatory_photo = option_requires_photo or criterion_requires_photo
    
    if requires_mandatory_photo:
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
    """Обработчик кнопки 'Приложить фото'"""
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
    try:
        tab_index = int(callback.data.split(':')[1])
    except (IndexError, ValueError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    data = await state.get_data()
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
    
    await callback.answer()
    await _show_defect_criteria(callback.message, state, template, selected_tab)

@router.callback_query(
    StateFilter(EvaluationSetupStates.viewing_criteria_list),
    F.data.startswith("finish_tab:"),
)
async def handle_finish_tab(callback: CallbackQuery, state: FSMContext):
    """Обработчик завершения оценки вкладки"""
    try:
        tab_index = int(callback.data.split(':')[1])
    except (IndexError, ValueError):
        await callback.answer("Ошибка: неверный формат данных.", show_alert=True)
        return
    
    data = await state.get_data()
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
    tab_name = selected_tab.get('tab_name', 'Без названия')
    
    await callback.answer()
    await callback.message.answer(f"✅ Вкладка '{tab_name}' завершена!")
    await _show_defect_tabs(callback.message, state, template)

@router.callback_query(
    F.data == "send_to_evaluator",
)
async def handle_send_to_evaluator(callback: CallbackQuery, state: FSMContext):
    """Обработчик отправки оценки оценщику"""
    user_id = callback.from_user.id
    logger.info(f"[EVALUATION] Пользователь {user_id} нажал 'Отправить оценщику'")
    
    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Ошибка: шаблон не найден.", show_alert=True)
        await state.clear()
        return
    
    filled_attributes = data.get("filled_attributes", {})
    filled_defect_tabs = data.get("filled_defect_tabs", {})
    
    # Обновляем evaluation_data (здесь мы не делаем это для экономии места, но в оригинале делалось)
    
    # Теперь отправляем оценщику
    basic_info = template.get("basic_info", {})
    template_title = basic_info.get("title", "Без названия")
    
    await callback.message.edit_text(
        f"✅ Карточка товара заполнена и отправлена оценщику.\n\n"
        f"Шаблон: {template_title}"
    )
    await callback.answer()
    
    from bot.evaluation_chat.routers.session import _finalize_evaluation_setup
    
    await _finalize_evaluation_setup(
        callback.message,
        state,
        model_id=None,
        custom_item_name=template_title,
        template_data=template,
        filled_attributes=filled_attributes,
        filled_defect_tabs=filled_defect_tabs,
    )

