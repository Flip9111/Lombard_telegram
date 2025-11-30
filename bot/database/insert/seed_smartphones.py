"""Seed script with test smartphone catalog data for bot testing.

The script creates a base electronics category, a smartphones subcategory,
attribute definitions, a default attribute template and several brands/models
covering both iOS and Android devices. The data is idempotent: running the
script multiple times will update existing rows or reuse them if they were
created earlier.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal, InvalidOperation
from typing import Iterable

from sqlalchemy import select

from bot.database.database import (
    SessionLocal,
    init_db,
    AttributeType,
    Brand,
    Category,
    Model,
    ModelAttributeTemplate,
    ModelAttributeTemplateItem,
)


ATTRIBUTE_DEFINITIONS: list[dict] = [
    {
        "key": "condition",
        "label": "Состояние устройства",
        "data_type": "select",
        "allowed_values": ["Новое", "Отличное", "Хорошее", "Удовлетворительное"],
        "help_text": "Общее состояние корпуса и экрана.",
    },
    {
        "key": "storage",
        "label": "Объём памяти",
        "data_type": "select",
        "allowed_values": ["64 ГБ", "128 ГБ", "256 ГБ", "512 ГБ", "1 ТБ"],
        "help_text": "Укажите установленный объём постоянной памяти.",
    },
    {
        "key": "color",
        "label": "Цвет корпуса",
        "data_type": "select",
        "allowed_values": [
            "Черный",
            "Белый",
            "Серебристый",
            "Фиолетовый",
            "Золотой",
            "Зеленый",
        ],
        "help_text": "Основной цвет корпуса устройства.",
    },
    {
        "key": "battery_health",
        "label": "Износ батареи",
        "data_type": "number",
        "allowed_values": None,
        "help_text": "Оценка ёмкости аккумулятора в процентах (0-100).",
    },
    {
        "key": "includes_box",
        "label": "Комплектность",
        "data_type": "select",
        "allowed_values": [
            "Полный комплект",
            "Только телефон",
            "Телефон + зарядка",
        ],
        "help_text": "Что входит в комплект поставки устройства.",
    },
    {
        "key": "has_screen_damage",
        "label": "Повреждения экрана",
        "data_type": "boolean",
        "allowed_values": None,
        "help_text": "Есть ли трещины, сколы или пятна на экране.",
    },
]


TEMPLATE_ITEM_DEFINITIONS: list[dict] = [
    {"key": "condition", "is_required": True},
    {"key": "storage", "is_required": True},
    {"key": "color", "is_required": False},
    {
        "key": "battery_health",
        "is_required": False,
        "config": {"min": 0, "max": 100, "suffix": "%"},
    },
    {"key": "includes_box", "is_required": True},
    {"key": "has_screen_damage", "is_required": True},
]


SMARTPHONE_DATA: dict[str, list[dict]] = {
    "Apple": [
        {
            "model_name": "iPhone 15 Pro Max 256GB",
            "base_price": "142000",
        },
        {
            "model_name": "iPhone 13 128GB",
            "base_price": "83000",
        },
        {
            "model_name": "iPhone SE (2022) 64GB",
            "base_price": "41000",
        },
    ],
    "Samsung": [
        {
            "model_name": "Galaxy S23 Ultra 256GB",
            "base_price": "119000",
        },
        {
            "model_name": "Galaxy A54 128GB",
            "base_price": "46000",
        },
    ],
    "Google": [
        {
            "model_name": "Pixel 8 Pro 128GB",
            "base_price": "99000",
        },
        {
            "model_name": "Pixel 7a 128GB",
            "base_price": "52000",
        },
    ],
    "Xiaomi": [
        {
            "model_name": "Xiaomi 13 Pro 256GB",
            "base_price": "68000",
        },
        {
            "model_name": "Redmi Note 12 Pro 128GB",
            "base_price": "34000",
        },
    ],
}


def _as_decimal(value: str | int | float | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Cannot convert {value!r} to Decimal") from exc


async def _ensure_category(
    session,
    name: str,
    parent_id: int | None,
) -> tuple[str, int]:
    stmt = select(Category).where(Category.name == name)
    if parent_id is None:
        stmt = stmt.where(Category.parent_id.is_(None))
    else:
        stmt = stmt.where(Category.parent_id == parent_id)
    result = await session.execute(stmt)
    category = result.scalars().first()
    if category is None:
        category = Category(name=name, parent_id=parent_id)
        session.add(category)
        await session.commit()
        await session.refresh(category)
    return category.name, category.id


async def _ensure_brand(session, name: str) -> tuple[str, int]:
    result = await session.execute(select(Brand).where(Brand.name == name))
    brand = result.scalars().first()
    if brand is None:
        brand = Brand(name=name)
        session.add(brand)
        await session.commit()
        await session.refresh(brand)
    return brand.name, brand.id


async def _ensure_attribute_type(session, definition: dict) -> int:
    key = definition["key"]
    result = await session.execute(select(AttributeType).where(AttributeType.key == key))
    attribute = result.scalars().first()
    if attribute is None:
        attribute = AttributeType(**definition)
        session.add(attribute)
    else:
        for field, value in definition.items():
            setattr(attribute, field, value)
    await session.commit()
    await session.refresh(attribute)
    return attribute.id


async def _ensure_template(
    session,
    *,
    name: str,
    category_id: int,
    item_specs: Iterable[dict],
    description: str | None,
) -> int:
    result = await session.execute(
        select(ModelAttributeTemplate).where(ModelAttributeTemplate.name == name)
    )
    template = result.scalars().first()
    if template is None:
        template = ModelAttributeTemplate(
            name=name,
            category_id=category_id,
            description=description,
        )
        session.add(template)
        await session.flush()
    else:
        template.description = description
        template.category_id = category_id
        await session.flush()

    for position, spec in enumerate(item_specs, start=1):
        attr_id = spec["attribute_type_id"]
        stmt = select(ModelAttributeTemplateItem).where(
            ModelAttributeTemplateItem.template_id == template.id,
            ModelAttributeTemplateItem.attribute_type_id == attr_id,
        )
        existing = (await session.execute(stmt)).scalars().first()
        if existing is None:
            session.add(
                ModelAttributeTemplateItem(
                    template_id=template.id,
                    attribute_type_id=attr_id,
                    position=position,
                    is_required=spec.get("is_required", True),
                    config=spec.get("config"),
                )
            )
        else:
            existing.position = position
            existing.is_required = spec.get("is_required", True)
            existing.config = spec.get("config")

    await session.commit()
    await session.refresh(template)
    return template.id


async def _ensure_model(
    session,
    *,
    brand_id: int,
    category_id: int,
    template_id: int,
    model_name: str,
    base_price,
    price_list_url: str | None = None,
) -> None:
    stmt = select(Model).where(
        Model.brand_id == brand_id,
        Model.model_name == model_name,
    )
    result = await session.execute(stmt)
    model = result.scalars().first()

    decimal_price = _as_decimal(base_price)

    if model is None:
        model = Model(
            brand_id=brand_id,
            category_id=category_id,
            model_name=model_name,
            base_price=decimal_price,
            price_list_url=price_list_url,
            attributes_template_id=template_id,
        )
        session.add(model)
    else:
        model.category_id = category_id
        model.attributes_template_id = template_id
        model.price_list_url = price_list_url
        if decimal_price is not None:
            model.base_price = decimal_price

    await session.commit()
    await session.refresh(model)


async def seed_smartphone_catalog() -> dict:
    await init_db()

    async with SessionLocal() as session:
        session.expire_on_commit = False
        electronics_name, electronics_id = await _ensure_category(session, "Электроника", None)
        smartphones_name, smartphones_id = await _ensure_category(session, "Смартфоны", electronics_id)

        attribute_map: dict[str, int] = {}
        for definition in ATTRIBUTE_DEFINITIONS:
            attribute_id = await _ensure_attribute_type(session, definition)
            attribute_map[definition["key"]] = attribute_id

        template_id = await _ensure_template(
            session,
            name="Стандартный профиль смартфона",
            category_id=smartphones_id,
            description=(
                "Базовый набор атрибутов для оценки смартфонов в тестовой среде."
            ),
            item_specs=[
                {**item, "attribute_type_id": attribute_map[item["key"]]}
                for item in TEMPLATE_ITEM_DEFINITIONS
            ],
        )

        brand_names: set[str] = set()
        model_names: list[str] = []

        for brand_name, models in SMARTPHONE_DATA.items():
            stored_brand_name, brand_id = await _ensure_brand(session, brand_name)
            brand_names.add(stored_brand_name)
            for model_info in models:
                await _ensure_model(
                    session,
                    brand_id=brand_id,
                    category_id=smartphones_id,
                    template_id=template_id,
                    model_name=model_info["model_name"],
                    base_price=model_info.get("base_price"),
                    price_list_url=model_info.get("price_list_url"),
                )
                model_names.append(f"{stored_brand_name} {model_info['model_name']}")

    return {
        "categories": [electronics_name, smartphones_name],
        "brands": sorted(brand_names),
        "models": model_names,
    }


def main() -> None:
    summary = asyncio.run(seed_smartphone_catalog())

    print("Категории:")
    for category in summary["categories"]:
        print(f"  - {category}")

    print("\nБренды:")
    for brand in summary["brands"]:
        print(f"  - {brand}")

    print("\nМодели:")
    for model in summary["models"]:
        print(f"  - {model}")


if __name__ == "__main__":
    main()

