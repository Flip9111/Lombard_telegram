from __future__ import annotations

from typing import Iterable, Optional, Sequence

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.database import Category, Brand, AttributeType, Model
from bot.database.schemas import (
    CategoryCreate,
    CategoryUpdate,
    BrandCreate,
    BrandUpdate,
    AttributeTypeCreate,
    AttributeTypeUpdate,
    ModelCreate,
    ModelUpdate,
)


class CatalogIntegrityError(RuntimeError):
    """Raised when catalog operations violate integrity constraints."""


class CategoryCRUD:
    @staticmethod
    async def list_all(db: AsyncSession) -> Sequence[Category]:
        result = await db.execute(
            select(Category).order_by(Category.parent_id.nullsfirst(), Category.name)
        )
        return result.scalars().all()

    @staticmethod
    async def get(db: AsyncSession, category_id: int) -> Optional[Category]:
        result = await db.execute(select(Category).where(Category.id == category_id))
        return result.scalars().first()

    @staticmethod
    async def create(db: AsyncSession, data: CategoryCreate) -> Category:
        category = Category(**data.model_dump())
        db.add(category)
        await CategoryCRUD._commit(db)
        await db.refresh(category)
        return category

    @staticmethod
    async def update(db: AsyncSession, category_id: int, data: CategoryUpdate) -> Category:
        category = await CategoryCRUD.get(db, category_id)
        if category is None:
            raise CatalogIntegrityError(f"Category {category_id} not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(category, field, value)
        await CategoryCRUD._commit(db)
        await db.refresh(category)
        return category

    @staticmethod
    async def delete(db: AsyncSession, category_id: int, *, force: bool = False) -> None:
        category = await CategoryCRUD.get(db, category_id)
        if category is None:
            return
        has_children = await CategoryCRUD._has_children(db, category_id)
        has_models = await CategoryCRUD._has_models(db, category_id)
        if not force and (has_children or has_models):
            raise CatalogIntegrityError("Category is in use; pass force=True to delete anyway")
        await db.delete(category)
        await CategoryCRUD._commit(db)

    @staticmethod
    async def _has_children(db: AsyncSession, category_id: int) -> bool:
        result = await db.execute(
            select(func.count(Category.id)).where(Category.parent_id == category_id)
        )
        return bool(result.scalar_one())

    @staticmethod
    async def _has_models(db: AsyncSession, category_id: int) -> bool:
        result = await db.execute(
            select(func.count(Model.id)).where(Model.category_id == category_id)
        )
        return bool(result.scalar_one())

    @staticmethod
    async def _commit(db: AsyncSession) -> None:
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise CatalogIntegrityError("Category operation failed") from exc


class BrandCRUD:
    @staticmethod
    async def list_all(db: AsyncSession) -> Sequence[Brand]:
        result = await db.execute(select(Brand).order_by(Brand.name))
        return result.scalars().all()

    @staticmethod
    async def get(db: AsyncSession, brand_id: int) -> Optional[Brand]:
        result = await db.execute(select(Brand).where(Brand.id == brand_id))
        return result.scalars().first()

    @staticmethod
    async def create(db: AsyncSession, data: BrandCreate) -> Brand:
        brand = Brand(**data.model_dump())
        db.add(brand)
        await BrandCRUD._commit(db)
        await db.refresh(brand)
        return brand

    @staticmethod
    async def update(db: AsyncSession, brand_id: int, data: BrandUpdate) -> Brand:
        brand = await BrandCRUD.get(db, brand_id)
        if brand is None:
            raise CatalogIntegrityError(f"Brand {brand_id} not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(brand, field, value)
        await BrandCRUD._commit(db)
        await db.refresh(brand)
        return brand

    @staticmethod
    async def delete(db: AsyncSession, brand_id: int, *, force: bool = False) -> None:
        brand = await BrandCRUD.get(db, brand_id)
        if brand is None:
            return
        if not force and brand.models:
            raise CatalogIntegrityError("Brand has linked models; pass force=True to delete")
        await db.delete(brand)
        await BrandCRUD._commit(db)

    @staticmethod
    async def _commit(db: AsyncSession) -> None:
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise CatalogIntegrityError("Brand operation failed") from exc


class AttributeTypeCRUD:
    @staticmethod
    async def list_all(db: AsyncSession) -> Sequence[AttributeType]:
        result = await db.execute(select(AttributeType).order_by(AttributeType.key))
        return result.scalars().all()

    @staticmethod
    async def get(db: AsyncSession, attribute_id: int) -> Optional[AttributeType]:
        result = await db.execute(select(AttributeType).where(AttributeType.id == attribute_id))
        return result.scalars().first()

    @staticmethod
    async def get_by_keys(db: AsyncSession, keys: Iterable[str]) -> Sequence[AttributeType]:
        stmt = select(AttributeType).where(AttributeType.key.in_(list(keys)))
        result = await db.execute(stmt)
        return result.scalars().all()

    @staticmethod
    async def create(db: AsyncSession, data: AttributeTypeCreate) -> AttributeType:
        attribute = AttributeType(**data.model_dump())
        db.add(attribute)
        await AttributeTypeCRUD._commit(db)
        await db.refresh(attribute)
        return attribute

    @staticmethod
    async def update(db: AsyncSession, attribute_id: int, data: AttributeTypeUpdate) -> AttributeType:
        attribute = await AttributeTypeCRUD.get(db, attribute_id)
        if attribute is None:
            raise CatalogIntegrityError(f"Attribute type {attribute_id} not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(attribute, field, value)
        await AttributeTypeCRUD._commit(db)
        await db.refresh(attribute)
        return attribute

    @staticmethod
    async def delete(db: AsyncSession, attribute_id: int) -> None:
        attribute = await AttributeTypeCRUD.get(db, attribute_id)
        if attribute is None:
            return
        if attribute.template_items:
            raise CatalogIntegrityError("Attribute type is used in templates")
        await db.delete(attribute)
        await AttributeTypeCRUD._commit(db)

    @staticmethod
    async def _commit(db: AsyncSession) -> None:
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise CatalogIntegrityError("Attribute type operation failed") from exc


class ModelCRUD:
    @staticmethod
    async def list_all(db: AsyncSession) -> Sequence[Model]:
        result = await db.execute(select(Model).order_by(Model.brand_id, Model.model_name))
        return result.scalars().all()

    @staticmethod
    async def list_by_category(db: AsyncSession, category_id: int) -> Sequence[Model]:
        result = await db.execute(
            select(Model).where(Model.category_id == category_id).order_by(Model.model_name)
        )
        return result.scalars().all()

    @staticmethod
    async def get(db: AsyncSession, model_id: int) -> Optional[Model]:
        result = await db.execute(select(Model).where(Model.id == model_id))
        return result.scalars().first()

    @staticmethod
    async def create(db: AsyncSession, data: ModelCreate) -> Model:
        model = Model(**data.model_dump())
        db.add(model)
        await ModelCRUD._commit(db)
        await db.refresh(model)
        return model

    @staticmethod
    async def update(db: AsyncSession, model_id: int, data: ModelUpdate) -> Model:
        model = await ModelCRUD.get(db, model_id)
        if model is None:
            raise CatalogIntegrityError(f"Model {model_id} not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(model, field, value)
        await ModelCRUD._commit(db)
        await db.refresh(model)
        return model

    @staticmethod
    async def delete(db: AsyncSession, model_id: int) -> None:
        model = await ModelCRUD.get(db, model_id)
        if model is None:
            return
        if model.evaluations:
            raise CatalogIntegrityError("Model has evaluation history and cannot be deleted")
        await db.delete(model)
        await ModelCRUD._commit(db)

    @staticmethod
    async def _commit(db: AsyncSession) -> None:
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise CatalogIntegrityError("Model operation failed") from exc

