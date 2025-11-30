from collections.abc import Iterable
from typing import List, Optional, Tuple

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bot.database.database import EvaluationSession, User


class EvaluationSessionCRUD:
    STATUS_PENDING = "pending"
    STATUS_ACTIVE = "active"
    STATUS_CLOSED = "closed"

    @staticmethod
    async def create_request(
        db: AsyncSession,
        operator_id: int,
        *,
        lot_code: str,
        lot_label: str,
        category_id: int | None = None,
        brand_id: int | None = None,
        model_id: int | None = None,
        custom_item_name: str | None = None,
    ) -> EvaluationSession:
        request = EvaluationSession(
            operator_id=operator_id,
            status=EvaluationSessionCRUD.STATUS_PENDING,
            lot_code=lot_code,
            lot_label=lot_label,
            category_id=category_id,
            brand_id=brand_id,
            model_id=model_id,
            custom_item_name=custom_item_name,
        )
        db.add(request)
        await db.commit()
        await db.refresh(request)
        return request

    @staticmethod
    async def get_pending_or_active_by_operator(db: AsyncSession, operator_id: int) -> Optional[EvaluationSession]:
        stmt = (
            select(EvaluationSession)
            .where(EvaluationSession.operator_id == operator_id)
            .where(EvaluationSession.status.in_(
                (EvaluationSessionCRUD.STATUS_PENDING, EvaluationSessionCRUD.STATUS_ACTIVE)
            ))
            .options(selectinload(EvaluationSession.operator), selectinload(EvaluationSession.evaluator))
        )
        result = await db.execute(stmt)
        return result.scalars().first()

    @staticmethod
    async def list_pending_or_active_for_operator(db: AsyncSession, operator_id: int) -> List[EvaluationSession]:
        stmt = (
            select(EvaluationSession)
            .where(EvaluationSession.operator_id == operator_id)
            .where(
                EvaluationSession.status.in_(
                    (EvaluationSessionCRUD.STATUS_PENDING, EvaluationSessionCRUD.STATUS_ACTIVE)
                )
            )
            .options(
                selectinload(EvaluationSession.operator),
                selectinload(EvaluationSession.evaluator),
                selectinload(EvaluationSession.category),
                selectinload(EvaluationSession.brand),
                selectinload(EvaluationSession.model),
            )
            .order_by(EvaluationSession.created_at.asc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def get_request_by_id(db: AsyncSession, request_id: int) -> Optional[EvaluationSession]:
        stmt = (
            select(EvaluationSession)
            .where(EvaluationSession.id == request_id)
            .options(
                selectinload(EvaluationSession.operator),
                selectinload(EvaluationSession.evaluator),
                selectinload(EvaluationSession.category),
                selectinload(EvaluationSession.brand),
                selectinload(EvaluationSession.model),
            )
        )
        result = await db.execute(stmt)
        return result.scalars().first()

    @staticmethod
    async def get_request_by_lot_code(db: AsyncSession, lot_code: str) -> Optional[EvaluationSession]:
        stmt = (
            select(EvaluationSession)
            .where(EvaluationSession.lot_code == lot_code)
            .options(
                selectinload(EvaluationSession.operator),
                selectinload(EvaluationSession.evaluator),
                selectinload(EvaluationSession.category),
                selectinload(EvaluationSession.brand),
                selectinload(EvaluationSession.model),
            )
        )
        result = await db.execute(stmt)
        return result.scalars().first()

    @staticmethod
    async def assign_evaluator(db: AsyncSession, request: EvaluationSession, evaluator_id: int) -> EvaluationSession:
        request.evaluator_id = evaluator_id
        request.status = EvaluationSessionCRUD.STATUS_ACTIVE
        request.restore_requested_by = None
        request.restore_requested_at = None
        await db.commit()
        await db.refresh(request, attribute_names=["status", "restore_requested_by", "restore_requested_at"])
        await db.refresh(request, attribute_names=["operator", "evaluator"])
        return request

    @staticmethod
    async def close_request(db: AsyncSession, request: EvaluationSession) -> EvaluationSession:
        request.status = EvaluationSessionCRUD.STATUS_CLOSED
        request.restore_requested_by = None
        request.restore_requested_at = None
        await db.commit()
        await db.refresh(request, attribute_names=["status", "restore_requested_by", "restore_requested_at"])
        await db.refresh(request, attribute_names=["operator", "evaluator"])
        return request

    @staticmethod
    async def reopen_request(db: AsyncSession, request: EvaluationSession) -> EvaluationSession:
        request.status = EvaluationSessionCRUD.STATUS_ACTIVE
        request.restore_requested_by = None
        request.restore_requested_at = None
        await db.commit()
        await db.refresh(request, attribute_names=["status", "restore_requested_by", "restore_requested_at"])
        await db.refresh(request, attribute_names=["operator", "evaluator"])
        return request

    @staticmethod
    async def set_restore_request(db: AsyncSession, request: EvaluationSession, requester_id: int) -> EvaluationSession:
        request.restore_requested_by = requester_id
        request.restore_requested_at = func.now()
        await db.commit()
        await db.refresh(request)
        return request

    @staticmethod
    async def clear_restore_request(db: AsyncSession, request: EvaluationSession) -> EvaluationSession:
        request.restore_requested_by = None
        request.restore_requested_at = None
        await db.commit()
        await db.refresh(request)
        return request

    @staticmethod
    async def close_all_for_operator(db: AsyncSession, operator_id: int) -> List[dict]:
        stmt = (
            select(
                EvaluationSession.id,
                EvaluationSession.status,
                EvaluationSession.lot_code,
                EvaluationSession.lot_label,
                User.t_id,
            )
            .join(User, EvaluationSession.evaluator_id == User.u_id, isouter=True)
            .where(EvaluationSession.operator_id == operator_id)
            .where(EvaluationSession.status.in_(
                (EvaluationSessionCRUD.STATUS_PENDING, EvaluationSessionCRUD.STATUS_ACTIVE)
            ))
        )
        result = await db.execute(stmt)
        rows = result.all()
        if not rows:
            return []

        session_ids = [row.id for row in rows]
        await db.execute(
            update(EvaluationSession)
            .where(EvaluationSession.id.in_(session_ids))
            .values(
                status=EvaluationSessionCRUD.STATUS_CLOSED,
                restore_requested_by=None,
                restore_requested_at=None,
            )
        )
        await db.commit()

        return [
            {
                "session_id": row.id,
                "previous_status": row.status,
                "evaluator_tg": row.t_id,
                "lot_code": row.lot_code,
                "lot_label": row.lot_label,
            }
            for row in rows
        ]

    @staticmethod
    async def list_active_for_user(db: AsyncSession, user: User) -> List[EvaluationSession]:
        if user is None:
            return []

        filters: Iterable
        if user.role in {"operator", "admin"}:
            filters = (
                EvaluationSession.operator_id == user.u_id,
                EvaluationSession.status == EvaluationSessionCRUD.STATUS_ACTIVE,
            )
        elif user.role == "evaluator":
            filters = (
                EvaluationSession.evaluator_id == user.u_id,
                EvaluationSession.status == EvaluationSessionCRUD.STATUS_ACTIVE,
            )
        else:
            return []

        stmt = (
            select(EvaluationSession)
            .where(*filters)
            .options(
                selectinload(EvaluationSession.operator),
                selectinload(EvaluationSession.evaluator),
                selectinload(EvaluationSession.category),
                selectinload(EvaluationSession.brand),
                selectinload(EvaluationSession.model),
            )
            .order_by(EvaluationSession.updated_at.desc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def get_active_for_user(db: AsyncSession, user: User) -> Optional[EvaluationSession]:
        sessions = await EvaluationSessionCRUD.list_active_for_user(db, user)
        return sessions[0] if sessions else None

    @staticmethod
    async def get_active_session_by_tg(db: AsyncSession, user_tg_id: int) -> Optional[Tuple[EvaluationSession, str]]:
        stmt_operator = (
            select(EvaluationSession)
            .join(User, EvaluationSession.operator_id == User.u_id)
            .where(User.t_id == user_tg_id)
            .where(EvaluationSession.status == EvaluationSessionCRUD.STATUS_ACTIVE)
            .options(
                selectinload(EvaluationSession.operator),
                selectinload(EvaluationSession.evaluator),
                selectinload(EvaluationSession.category),
                selectinload(EvaluationSession.brand),
                selectinload(EvaluationSession.model),
            )
        )
        operator_result = await db.execute(stmt_operator)
        operator_session = operator_result.scalars().first()
        if operator_session:
            return operator_session, "operator"

        stmt_evaluator = (
            select(EvaluationSession)
            .join(User, EvaluationSession.evaluator_id == User.u_id)
            .where(User.t_id == user_tg_id)
            .where(EvaluationSession.status == EvaluationSessionCRUD.STATUS_ACTIVE)
            .options(
                selectinload(EvaluationSession.operator),
                selectinload(EvaluationSession.evaluator),
                selectinload(EvaluationSession.category),
                selectinload(EvaluationSession.brand),
                selectinload(EvaluationSession.model),
            )
        )
        evaluator_result = await db.execute(stmt_evaluator)
        evaluator_session = evaluator_result.scalars().first()
        if evaluator_session:
            return evaluator_session, "evaluator"

        return None

