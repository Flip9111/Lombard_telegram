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

from bot.settings import ALL_KEYBOARD

from bot.evaluation_chat.routers.common import (
    EvaluationSetupStates,
    FILL_ATTR_CALLBACK_PREFIX, EDIT_ATTR_CALLBACK_PREFIX, AI_FILL_CALLBACK, DEEPSEEK_FILL_CALLBACK,
    CANCEL_CALLBACK,
    _check_required_fields
)

router = Router(name="evaluation_attributes")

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
        text_lines.append("<b>Заполнено:</b>")
        for key, value in filled_attributes.items():
            text_lines.append(f"• {key}: {value}")
        text_lines.append("")
    
    # Считаем обязательные атрибуты
    missing_required = _check_required_fields(template, filled_attributes)
    if missing_required:
        text_lines.append(f"⚠️ <b>Осталось заполнить обязательные:</b> {', '.join(missing_required)}\n")
    else:
        text_lines.append("✅ Все обязательные поля заполнены!\n")
    
    text_lines.append("Выберите атрибут для заполнения:")
    
    # Строим клавиатуру
    builder = InlineKeyboardBuilder()
    
    # Кнопки для атрибутов
    for idx, attr in enumerate(product_attributes):
        attr_name = attr.get("name", f"Атрибут {idx+1}")
        is_required = attr.get("is_required", False)
        is_filled = attr_name in filled_attributes
        
        status_icon = "✅" if is_filled else ("🔴" if is_required else "⚪")
        button_text = f"{status_icon} {attr_name}"
        
        builder.button(text=button_text, callback_data=f"{FILL_ATTR_CALLBACK_PREFIX}{idx}")
    
    # Кнопки AI/DeepSeek заполнения (если есть фото)
    # TODO: Проверить наличие фото
    
    # Кнопка "Далее" (доступна если все обязательные заполнены)
    if not missing_required:
        builder.button(text="✅ Далее к дефектам", callback_data="finish_attributes")
    
    builder.button(text="✖️ Отмена", callback_data=CANCEL_CALLBACK)
    
    builder.adjust(1)
    
    await message.edit_text(
        "\n".join(text_lines),
        reply_markup=builder.as_markup(),
        parse_mode=ParseMode.HTML
    )

async def _show_card_summary(message: Message, state: FSMContext, template: dict) -> None:
    """Показать сводку карточки перед переходом к дефектам"""
    # Просто переходим к дефектам
    from bot.evaluation_chat.routers.defects import _show_defect_tabs
    await _show_defect_tabs(message, state, template)

@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_card),
    F.data.startswith(FILL_ATTR_CALLBACK_PREFIX),
)
async def handle_fill_attribute_choice(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора атрибута для заполнения"""
    try:
        attr_index = int(callback.data[len(FILL_ATTR_CALLBACK_PREFIX):])
    except (ValueError, TypeError):
        await callback.answer("Ошибка выбора атрибута.", show_alert=True)
        return

    data = await state.get_data()
    template = data.get("template_data")
    if not template:
        await callback.answer("Шаблон не найден.", show_alert=True)
        return
    
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    
    if attr_index >= len(product_attributes):
        await callback.answer("Атрибут не найден.", show_alert=True)
        return
        
    attribute = product_attributes[attr_index]
    attr_name = attribute.get("name", "")
    options = attribute.get("options", [])
    
    await state.update_data(
        current_attribute_index=attr_index,
        current_attribute_name=attr_name,
        current_attribute_options=options
    )
    
    # Показываем варианты выбора или просим ввести текст
    if options:
        # Показываем опции
        builder = InlineKeyboardBuilder()
        for option in options:
            builder.button(text=option, callback_data=f"attr_opt:{attr_index}:{option}")
        
        builder.button(text="⬅️ Назад", callback_data="back_to_attributes_list")
        builder.adjust(1)
        
        await callback.message.edit_text(
            f"Выберите значение для <b>{attr_name}</b>:",
            reply_markup=builder.as_markup(),
            parse_mode=ParseMode.HTML
        )
    else:
        # Просим ввести текст
        await state.set_state(EvaluationSetupStates.filling_attribute)
        
        builder = InlineKeyboardBuilder()
        builder.button(text="⬅️ Назад", callback_data="back_to_attributes_list")
        
        await callback.message.edit_text(
            f"Введите значение для <b>{attr_name}</b>:",
            reply_markup=builder.as_markup(),
            parse_mode=ParseMode.HTML
        )
    
    await callback.answer()

@router.callback_query(
    F.data.startswith("attr_opt:"),
)
async def handle_attribute_option_choice(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора опции атрибута"""
    try:
        parts = callback.data.split(":")
        attr_index = int(parts[1])
        value = parts[2]
    except (ValueError, IndexError):
        await callback.answer("Ошибка данных.", show_alert=True)
        return
    
    await _save_attribute_value(callback.message, state, attr_index, value)
    await callback.answer("Сохранено")

@router.message(
    StateFilter(EvaluationSetupStates.filling_attribute),
    F.content_type == "text",
)
async def handle_attribute_text_input(message: Message, state: FSMContext):
    """Обработчик ввода текстового значения атрибута"""
    if message.text in ALL_KEYBOARD:
        # Игнорируем кнопки меню
        return

    data = await state.get_data()
    attr_index = data.get("current_attribute_index")
    
    if attr_index is not None:
        await _save_attribute_value(message, state, attr_index, message.text)
    else:
        await message.answer("Ошибка: не выбран атрибут.")
        await _return_to_list(message, state)

async def _save_attribute_value(message: Message, state: FSMContext, attr_index: int, value: str):
    """Сохранить значение атрибута и вернуться к списку"""
    data = await state.get_data()
    filled_attributes = data.get("filled_attributes", {})
    template = data.get("template_data")
    
    basic_info = template.get("basic_info", {})
    product_attributes = basic_info.get("product_attributes", [])
    
    if attr_index < len(product_attributes):
        attr_name = product_attributes[attr_index].get("name")
        if attr_name:
            filled_attributes[attr_name] = value
            await state.update_data(filled_attributes=filled_attributes)
    
    await _return_to_list(message, state)

async def _return_to_list(message: Message, state: FSMContext):
    """Вернуться к списку атрибутов"""
    data = await state.get_data()
    template = data.get("template_data")
    await state.set_state(EvaluationSetupStates.filling_card)
    await _show_attributes_list(message, state, template)

@router.callback_query(
    F.data == "back_to_attributes_list",
)
async def handle_back_to_attributes_list(callback: CallbackQuery, state: FSMContext):
    """Обработчик возврата к списку атрибутов"""
    await callback.answer()
    data = await state.get_data()
    template = data.get("template_data")
    await state.set_state(EvaluationSetupStates.filling_card)
    await _show_attributes_list(callback.message, state, template)

@router.callback_query(
    StateFilter(EvaluationSetupStates.filling_card),
    F.data == "finish_attributes",
)
async def handle_finish_attributes(callback: CallbackQuery, state: FSMContext):
    """Обработчик завершения заполнения атрибутов"""
    data = await state.get_data()
    template = data.get("template_data")
    filled_attributes = data.get("filled_attributes", {})
    
    # Проверяем обязательные поля еще раз
    missing = _check_required_fields(template, filled_attributes)
    if missing:
        await callback.answer(f"Заполните обязательные поля: {', '.join(missing)}", show_alert=True)
        return
    
    await callback.answer()
    await _show_card_summary(callback.message, state, template)
