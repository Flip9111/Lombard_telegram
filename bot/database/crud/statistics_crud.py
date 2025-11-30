import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from sqlalchemy import func, or_, and_, Row, RowMapping
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from bot.database.database import User, Dialogue, SessionLocal
from bot.settings import TIMEZONE


class StatisticsCRUD:
    @staticmethod
    async def get_total_users(db: AsyncSession):
        result = await db.execute(select(User.t_id))
        total_users = result.scalars().all()
        return total_users

    @staticmethod
    async def get_users_count_for_period(db: AsyncSession, days: int) -> int:
        time_threshold = datetime.now(TIMEZONE) - timedelta(days=days)
        result = await db.execute(
            select(func.count(User.u_id)).where(User.recent_action >= time_threshold)
        )
        users_count = result.scalar()
        return users_count


    async def get_users_with_multiple_interactions(db: AsyncSession) -> int:
        subquery = (
            select(Dialogue.user_id)
            .group_by(Dialogue.user_id)  # Группируем по user_id
            .subquery()  # Превращаем результат в подзапрос
        )
        result = await db.execute(select(subquery.c.user_id))  # Получаем user_id из подзапроса
        user_ids = len(set(result.scalars().all()))
        return user_ids

    @staticmethod
    async def get_users_with_multiple_interactions_in_period(db: AsyncSession, days: int) -> int:
        time_threshold = datetime.now(TIMEZONE) - timedelta(days=days)
        result = await db.execute(
            select(func.count(func.distinct(Dialogue.user_id)))
            .where(Dialogue.creation_time >= time_threshold)
        )
        users_count = result.scalar()
        return users_count

    @staticmethod
    async def get_users_with_no_actions(db: AsyncSession) -> int:
        default_recent_action = datetime(2024, 7, 8, 9, 41, tzinfo=timezone(timedelta(hours=3)))
        time_threshold = timedelta(seconds=30)
        # 1. Имеют default_recent_action
        # ИЛИ
        # 2. Подключились более 30 секунд назад и не совершили действий после первых 30 секунд
        result = await db.execute(
            select(func.count(User.u_id)).where(
                or_(
                    User.recent_action == default_recent_action,
                    User.recent_action - User.connection_time <= time_threshold  # последнее действие было в первые 30 секунд
                )
            )
        )
        count = result.scalar()
        return count

    @staticmethod
    async def get_action_count_in_period(db: AsyncSession, action_type: str, days: int) -> int:
        time_threshold = datetime.now(TIMEZONE) - timedelta(days=days)
        result = await db.execute(
            select(func.count(Dialogue.d_id))
            .where(
                and_(
                    Dialogue.creation_time >= time_threshold,
                    Dialogue.topic == action_type
                )
            )
        )
        count = result.scalar()
        return count


