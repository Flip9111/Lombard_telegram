from __future__ import annotations

from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.database import ModelAttributeTemplate, ModelAttributeTemplateItem
from bot.database.schemas import (
    ModelAttributeTemplateCreate,
    ModelAttributeTemplateUpdate,
    TemplateItemCreate,
)
from .catalog_crud import CatalogIntegrityError


class AttributeTemplateCRUD:
    @staticmethod
    async def list_all(db: AsyncSession) -> Sequence[ModelAttributeTemplate]:
        stmt = select(ModelAttributeTemplate).order_by(ModelAttributeTemplate.name)
        result = await db.execute(stmt)
        return result.scalars().all()

    @staticmethod
    async def list_by_category(db: AsyncSession, category_id: int) -> Sequence[ModelAttributeTemplate]:
        stmt = (
            select(ModelAttributeTemplate)
            .where(ModelAttributeTemplate.category_id == category_id)
            .order_by(ModelAttributeTemplate.name)
        )
        result = await db.execute(stmt)
        return result.scalars().all()

    @staticmethod
    async def get(db: AsyncSession, template_id: int) -> Optional[ModelAttributeTemplate]:
        result = await db.execute(
            select(ModelAttributeTemplate).where(ModelAttributeTemplate.id == template_id)
        )
        return result.scalars().first()

    @staticmethod
    async def create(db: AsyncSession, data: ModelAttributeTemplateCreate) -> ModelAttributeTemplate:
        template = ModelAttributeTemplate(
            name=data.name,
            category_id=data.category_id,
            description=data.description,
            is_active=data.is_active,
        )
        db.add(template)
        await db.flush()
        if data.items:
            AttributeTemplateCRUD._apply_items(template, data.items)
        await AttributeTemplateCRUD._commit(db)
        await db.refresh(template)
        return template

    @staticmethod
    async def update(db: AsyncSession, template_id: int, data: ModelAttributeTemplateUpdate) -> ModelAttributeTemplate:
        template = await AttributeTemplateCRUD.get(db, template_id)
        if template is None:
            raise CatalogIntegrityError(f"Template {template_id} not found")

        fields = data.model_dump(exclude_unset=True, exclude={'items'})
        for field, value in fields.items():
            setattr(template, field, value)

        if data.items is not None:
            template.items.clear()
            await db.flush()
            AttributeTemplateCRUD._apply_items(template, data.items)

        await AttributeTemplateCRUD._commit(db)
        await db.refresh(template)
        return template

    @staticmethod
    async def delete(db: AsyncSession, template_id: int) -> None:
        template = await AttributeTemplateCRUD.get(db, template_id)
        if template is None:
            return
        if template.models:
            raise CatalogIntegrityError("Template is assigned to models and cannot be deleted")
        await db.delete(template)
        await AttributeTemplateCRUD._commit(db)

    @staticmethod
    def _apply_items(template: ModelAttributeTemplate, items: Sequence[TemplateItemCreate]) -> None:
        for position, item in enumerate(items):
            payload = item.model_dump()
            position_value = payload.pop('position', position)
            template.items.append(
                ModelAttributeTemplateItem(
                    template_id=template.id,
                    position=position_value,
                    **payload,
                )
            )

    @staticmethod
    async def _commit(db: AsyncSession) -> None:
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise CatalogIntegrityError("Template operation failed") from exc

