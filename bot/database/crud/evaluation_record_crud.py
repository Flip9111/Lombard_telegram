from __future__ import annotations

from datetime import datetime
from typing import Optional, Sequence

from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.database import Evaluation, ChangeLog
from bot.database.schemas import (
    EvaluationCreate,
    EvaluationUpdate,
    ChangeLogCreate,
)
from .catalog_crud import CatalogIntegrityError


class EvaluationRecordCRUD:
    @staticmethod
    async def get(db: AsyncSession, evaluation_id: int) -> Optional[Evaluation]:
        result = await db.execute(select(Evaluation).where(Evaluation.id == evaluation_id))
        return result.scalars().first()

    @staticmethod
    async def list_by_model(db: AsyncSession, model_id: int) -> Sequence[Evaluation]:
        stmt = select(Evaluation).where(Evaluation.model_id == model_id).order_by(Evaluation.created_at.desc())
        result = await db.execute(stmt)
        return result.scalars().all()

    @staticmethod
    async def list_in_period(
        db: AsyncSession,
        *,
        start: datetime,
        end: datetime,
        inspector_id: Optional[int] = None,
    ) -> Sequence[Evaluation]:
        conditions = [Evaluation.created_at >= start, Evaluation.created_at <= end]
        if inspector_id is not None:
            conditions.append(Evaluation.inspector_id == inspector_id)
        stmt = select(Evaluation).where(and_(*conditions)).order_by(Evaluation.created_at.desc())
        result = await db.execute(stmt)
        return result.scalars().all()

    @staticmethod
    async def create(db: AsyncSession, data: EvaluationCreate) -> Evaluation:
        evaluation = Evaluation(**data.model_dump())
        db.add(evaluation)
        await db.commit()
        await db.refresh(evaluation)
        return evaluation

    @staticmethod
    async def update(db: AsyncSession, evaluation_id: int, data: EvaluationUpdate) -> Evaluation:
        evaluation = await EvaluationRecordCRUD.get(db, evaluation_id)
        if evaluation is None:
            raise CatalogIntegrityError(f"Evaluation {evaluation_id} not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(evaluation, field, value)
        await db.commit()
        await db.refresh(evaluation)
        return evaluation

    @staticmethod
    async def delete(db: AsyncSession, evaluation_id: int) -> None:
        evaluation = await EvaluationRecordCRUD.get(db, evaluation_id)
        if evaluation is None:
            return
        await db.delete(evaluation)
        await db.commit()

    @staticmethod
    async def aggregate_average_price(
        db: AsyncSession,
        *,
        model_id: int,
        start: datetime,
        end: datetime,
    ) -> Optional[float]:
        stmt = (
            select(func.avg(Evaluation.final_price))
            .where(Evaluation.model_id == model_id)
            .where(Evaluation.created_at >= start)
            .where(Evaluation.created_at <= end)
        )
        result = await db.execute(stmt)
        value = result.scalar_one_or_none()
        return float(value) if value is not None else None


class ChangeLogCRUD:
    @staticmethod
    async def create(db: AsyncSession, data: ChangeLogCreate) -> ChangeLog:
        entry = ChangeLog(**data.model_dump())
        db.add(entry)
        await db.commit()
        await db.refresh(entry)
        return entry

    @staticmethod
    async def list_for_entity(
        db: AsyncSession,
        *,
        entity_type: str,
        entity_id: int,
        limit: int = 50,
    ) -> Sequence[ChangeLog]:
        stmt = (
            select(ChangeLog)
            .where(ChangeLog.entity_type == entity_type)
            .where(ChangeLog.entity_id == entity_id)
            .order_by(ChangeLog.created_at.desc())
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()

