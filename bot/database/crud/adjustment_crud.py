from __future__ import annotations

from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.database import DefectType, SeverityLevel, AdjustmentRule
from bot.database.schemas import (
    DefectTypeCreate,
    DefectTypeUpdate,
    SeverityLevelCreate,
    SeverityLevelUpdate,
    AdjustmentRuleCreate,
    AdjustmentRuleUpdate,
)
from .catalog_crud import CatalogIntegrityError


class DefectTypeCRUD:
    @staticmethod
    async def list_all(db: AsyncSession) -> Sequence[DefectType]:
        result = await db.execute(select(DefectType).order_by(DefectType.name))
        return result.scalars().all()

    @staticmethod
    async def get(db: AsyncSession, defect_id: int) -> Optional[DefectType]:
        result = await db.execute(select(DefectType).where(DefectType.id == defect_id))
        return result.scalars().first()

    @staticmethod
    async def create(db: AsyncSession, data: DefectTypeCreate) -> DefectType:
        defect = DefectType(**data.model_dump())
        db.add(defect)
        await _commit(db, "Defect type operation failed")
        await db.refresh(defect)
        return defect

    @staticmethod
    async def update(db: AsyncSession, defect_id: int, data: DefectTypeUpdate) -> DefectType:
        defect = await DefectTypeCRUD.get(db, defect_id)
        if defect is None:
            raise CatalogIntegrityError(f"Defect type {defect_id} not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(defect, field, value)
        await _commit(db, "Defect type operation failed")
        await db.refresh(defect)
        return defect

    @staticmethod
    async def delete(db: AsyncSession, defect_id: int) -> None:
        defect = await DefectTypeCRUD.get(db, defect_id)
        if defect is None:
            return
        if defect.rules:
            raise CatalogIntegrityError("Defect type is referenced by adjustment rules")
        await db.delete(defect)
        await _commit(db, "Defect type operation failed")


class SeverityLevelCRUD:
    @staticmethod
    async def list_all(db: AsyncSession) -> Sequence[SeverityLevel]:
        result = await db.execute(select(SeverityLevel).order_by(SeverityLevel.name))
        return result.scalars().all()

    @staticmethod
    async def get(db: AsyncSession, severity_id: int) -> Optional[SeverityLevel]:
        result = await db.execute(select(SeverityLevel).where(SeverityLevel.id == severity_id))
        return result.scalars().first()

    @staticmethod
    async def create(db: AsyncSession, data: SeverityLevelCreate) -> SeverityLevel:
        severity = SeverityLevel(**data.model_dump())
        db.add(severity)
        await _commit(db, "Severity level operation failed")
        await db.refresh(severity)
        return severity

    @staticmethod
    async def update(db: AsyncSession, severity_id: int, data: SeverityLevelUpdate) -> SeverityLevel:
        severity = await SeverityLevelCRUD.get(db, severity_id)
        if severity is None:
            raise CatalogIntegrityError(f"Severity level {severity_id} not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(severity, field, value)
        await _commit(db, "Severity level operation failed")
        await db.refresh(severity)
        return severity

    @staticmethod
    async def delete(db: AsyncSession, severity_id: int) -> None:
        severity = await SeverityLevelCRUD.get(db, severity_id)
        if severity is None:
            return
        if severity.rules:
            raise CatalogIntegrityError("Severity level is referenced by adjustment rules")
        await db.delete(severity)
        await _commit(db, "Severity level operation failed")


class AdjustmentRuleCRUD:
    @staticmethod
    async def list_all(db: AsyncSession) -> Sequence[AdjustmentRule]:
        stmt = select(AdjustmentRule).order_by(AdjustmentRule.priority.desc(), AdjustmentRule.id)
        result = await db.execute(stmt)
        return result.scalars().all()

    @staticmethod
    async def list_active(db: AsyncSession) -> Sequence[AdjustmentRule]:
        stmt = (
            select(AdjustmentRule)
            .where(AdjustmentRule.is_active.is_(True))
            .order_by(AdjustmentRule.priority.desc(), AdjustmentRule.id)
        )
        result = await db.execute(stmt)
        return result.scalars().all()

    @staticmethod
    async def get(db: AsyncSession, rule_id: int) -> Optional[AdjustmentRule]:
        result = await db.execute(select(AdjustmentRule).where(AdjustmentRule.id == rule_id))
        return result.scalars().first()

    @staticmethod
    async def create(db: AsyncSession, data: AdjustmentRuleCreate) -> AdjustmentRule:
        rule = AdjustmentRule(**data.model_dump())
        db.add(rule)
        await _commit(db, "Adjustment rule operation failed")
        await db.refresh(rule)
        return rule

    @staticmethod
    async def update(db: AsyncSession, rule_id: int, data: AdjustmentRuleUpdate) -> AdjustmentRule:
        rule = await AdjustmentRuleCRUD.get(db, rule_id)
        if rule is None:
            raise CatalogIntegrityError(f"Adjustment rule {rule_id} not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(rule, field, value)
        await _commit(db, "Adjustment rule operation failed")
        await db.refresh(rule)
        return rule

    @staticmethod
    async def delete(db: AsyncSession, rule_id: int) -> None:
        rule = await AdjustmentRuleCRUD.get(db, rule_id)
        if rule is None:
            return
        await db.delete(rule)
        await _commit(db, "Adjustment rule operation failed")


async def _commit(db: AsyncSession, message: str) -> None:
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise CatalogIntegrityError(message) from exc

