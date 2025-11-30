from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Iterable

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bot.database.database import (
    AdjustmentRule,
    AttributeType,
    Category,
    DefectType,
    Model,
    ModelAttributeTemplate,
    ModelAttributeTemplateItem,
    SeverityLevel,
)


def _serialize_decimal(value: Decimal | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return value


async def _load_models(
    db: AsyncSession,
    model_ids: Iterable[int],
) -> list[Model]:
    stmt: Select[Model] = (
        select(Model)
        .where(Model.id.in_(list(model_ids)))
        .options(
            selectinload(Model.brand),
            selectinload(Model.category),
            selectinload(Model.attributes_template)
            .selectinload(ModelAttributeTemplate.items)
            .selectinload(ModelAttributeTemplateItem.attribute_type),
        )
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def _build_category_path(
    db: AsyncSession,
    category: Category | None,
) -> list[dict[str, Any]]:
    if category is None:
        return []

    path: list[dict[str, Any]] = []
    visited: set[int] = set()
    current: Category | None = category
    while current is not None:
        path.append({"id": current.id, "name": current.name})
        if current.parent_id is None:
            break
        if current.parent_id in visited:
            break
        visited.add(current.id)
        current = await db.get(Category, current.parent_id)
    path.reverse()
    return path


async def _load_adjustment_rules(
    db: AsyncSession,
    *,
    model_id: int,
    category_ids: Iterable[int],
) -> list[AdjustmentRule]:
    category_ids = list(category_ids)
    conditions = [AdjustmentRule.model_id == model_id]
    if category_ids:
        conditions.append(AdjustmentRule.category_id.in_(category_ids))
    stmt: Select[AdjustmentRule] = (
        select(AdjustmentRule)
        .where(or_(*conditions))
        .options(
            selectinload(AdjustmentRule.category),
            selectinload(AdjustmentRule.model),
            selectinload(AdjustmentRule.defect_type),
            selectinload(AdjustmentRule.severity_level),
        )
        .order_by(AdjustmentRule.priority.desc(), AdjustmentRule.id)
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


def _serialize_attribute_type(attribute: AttributeType) -> dict[str, Any]:
    return {
        "id": attribute.id,
        "key": attribute.key,
        "label": attribute.label,
        "data_type": attribute.data_type,
        "allowed_values": attribute.allowed_values,
        "help_text": attribute.help_text,
    }


def _serialize_template(
    template: ModelAttributeTemplate | None,
) -> dict[str, Any] | None:
    if template is None:
        return None
    items = sorted(template.items, key=lambda item: item.position)
    serialized_items = []
    for item in items:
        serialized_items.append(
            {
                "id": item.id,
                "position": item.position,
                "is_required": item.is_required,
                "config": item.config,
                "attribute": _serialize_attribute_type(item.attribute_type),
            }
        )
    return {
        "id": template.id,
        "name": template.name,
        "description": template.description,
        "is_active": template.is_active,
        "items": serialized_items,
    }


def _serialize_defect(defect: DefectType | None) -> dict[str, Any] | None:
    if defect is None:
        return None
    return {
        "id": defect.id,
        "name": defect.name,
        "description": defect.description,
    }


def _serialize_severity(severity: SeverityLevel | None) -> dict[str, Any] | None:
    if severity is None:
        return None
    return {
        "id": severity.id,
        "name": severity.name,
        "adjustment_type": severity.adjustment_type,
        "value": _serialize_decimal(severity.value),
    }


def _serialize_adjustment_rule(rule: AdjustmentRule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "name": rule.name,
        "condition": rule.condition,
        "adjustment_type": rule.adjustment_type,
        "value": _serialize_decimal(rule.value),
        "priority": rule.priority,
        "note": rule.note,
        "is_active": rule.is_active,
        "category": (
            {"id": rule.category.id, "name": rule.category.name}
            if rule.category
            else None
        ),
        "model_id": rule.model_id,
        "defect_type": _serialize_defect(rule.defect_type),
        "severity_level": _serialize_severity(rule.severity_level),
    }


async def build_models_export_payload(
    db: AsyncSession,
    model_ids: Iterable[int],
) -> tuple[dict[str, Any], list[int]]:
    normalized_ids = sorted({int(model_id) for model_id in model_ids})
    if not normalized_ids:
        return {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "models": [],
        }, []

    models = await _load_models(db, normalized_ids)
    found_ids = {model.id for model in models}
    missing_ids = [model_id for model_id in normalized_ids if model_id not in found_ids]

    exported_models = []
    for model in models:
        category_path = await _build_category_path(db, model.category)
        category_ids = [node["id"] for node in category_path]
        template_data = _serialize_template(model.attributes_template)
        adjustment_rules = await _load_adjustment_rules(
            db,
            model_id=model.id,
            category_ids=category_ids,
        )
        exported_models.append(
            {
                "model": {
                    "id": model.id,
                    "model_name": model.model_name,
                    "base_price": _serialize_decimal(model.base_price),
                    "price_list_url": model.price_list_url,
                    "attributes_template_id": model.attributes_template_id,
                },
                "brand": (
                    {"id": model.brand.id, "name": model.brand.name}
                    if model.brand
                    else None
                ),
                "category_path": category_path,
                "attribute_template": template_data,
                "adjustment_rules": [
                    _serialize_adjustment_rule(rule) for rule in adjustment_rules
                ],
            }
        )

    payload = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "models": exported_models,
    }
    return payload, missing_ids


