from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger
from sqlalchemy import select

from bot.database.database import SessionLocal, Category, Brand, Model
from bot.database.item_template_loader import ItemTemplateLoader
from bot.json_templates.template_loader import TemplateLoader
from bot.json_evaluations.evaluation_handler import EvaluationHandler
from bot.evaluation_chat.routers.common import (
    EvaluationSetupStates,
    CATEGORY_CALLBACK_PREFIX, BRAND_CALLBACK_PREFIX, MODEL_CALLBACK_PREFIX,
    TEMPLATE_CALLBACK_PREFIX, TEMPLATE_OTHER_CALLBACK, BACK_CALLBACK, CANCEL_CALLBACK,
    _append_control_buttons, _path_to_category_path, _format_path_text
)

router = Router(name="evaluation_selection")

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
    
    # Кнопка "Другое"
    builder.button(text="Другое", callback_data=TEMPLATE_OTHER_CALLBACK)
    
    _append_control_buttons(builder, add_back=True)
    builder.adjust(1)
    
    return builder.as_markup(), templates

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
        await callback.answer("Начните выбор сначала.", show_alert=True)
        return

    models = await _list_models_for_brand(category_id, brand_id)
    model_name = next((name for mid, name in models if mid == model_id), None)
    if model_name is None:
        await callback.answer("Модель не найдена.", show_alert=True)
        return

    await state.update_data(selected_model=model_id, selected_model_name=model_name)
    await callback.message.edit_text(f"Выбрана модель: {model_name}")
    await callback.answer()
    
    from bot.evaluation_chat.routers.session import _finalize_evaluation_setup
    await _finalize_evaluation_setup(
        callback.message,
        state,
        model_id=model_id,
        custom_item_name=None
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
    from bot.evaluation_chat.routers.attributes import _start_filling_card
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
    )
    await callback.message.edit_text(
        "Выберите категорию:",
        reply_markup=markup,
    )
    await callback.answer()
