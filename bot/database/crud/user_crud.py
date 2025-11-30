from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from bot.database.database import User, SessionLocal
from bot.database.schemas import UserCreate, UserUpdate, UserResponse
from bot.settings import TIMEZONE, Env


class UserCRUD:
    @staticmethod
    async def create_user(db: AsyncSession, user: UserCreate) -> UserResponse:
        new_user = User(
            t_id=user.t_id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            connection_time=user.connection_time or datetime.now(tz=TIMEZONE),  # Передаем datetime объект
            operations_done=0,
            recent_action=datetime.now(tz=TIMEZONE),
            role=("admin" if user.t_id in Env.ADMIN_IDS else (user.role or "user"))
        )
        db.add(new_user)
        await db.commit()
        await db.refresh(new_user)

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: int) -> Optional[UserResponse]:
        result = await db.execute(
            select(User)
            .options(selectinload(User.dialogues))
            .where(User.u_id == user_id)
        )
        user = result.scalars().first()
        return UserResponse.from_orm(user) if user else None

    @staticmethod
    async def fetch_user_by_id(db: AsyncSession, user_id: int) -> Optional[User]:
        result = await db.execute(
            select(User)
            .where(User.u_id == user_id)
        )
        return result.scalars().first()

    @staticmethod
    async def fetch_user_by_tg_id(db: AsyncSession, user_tg_id: int) -> Optional[User]:
        result = await db.execute(
            select(User)
            .where(User.t_id == user_tg_id)
        )
        user = result.scalars().first()
        if user and user.t_id in Env.ADMIN_IDS and user.role != "admin":
            user.role = "admin"
            await db.commit()
            await db.refresh(user)
        return user

    @staticmethod
    async def get_user_by_tg_id(user_tg_id: int) -> Optional[UserResponse]:
        async with SessionLocal() as db:
            result = await db.execute(
                select(User)
                .options(selectinload(User.dialogues))
                .where(User.t_id == user_tg_id)
            )
            user = result.scalars().first()
            if user and user.t_id in Env.ADMIN_IDS and user.role != "admin":
                user.role = "admin"
                await db.commit()
                await db.refresh(user)
            return UserResponse.from_orm(user) if user else None

    @staticmethod
    async def get_user_u_id_by_tg_id(db: AsyncSession, user_tg_id: int) -> int:
        result = await db.execute(
            select(User)
            .options(selectinload(User.dialogues))
            .where(User.t_id == user_tg_id)
        )
        user = result.scalars().first()
        return UserResponse.from_orm(user).u_id if user else None

    @staticmethod
    async def get_all_users(db: AsyncSession) -> List[UserResponse]:
        result = await db.execute(select(User))
        users = result.scalars().all()
        return [UserResponse.from_orm(user) for user in users]

    @staticmethod
    async def get_users_by_role(db: AsyncSession, role: str) -> List[UserResponse]:
        result = await db.execute(
            select(User)
            .where(User.role == role)
        )
        users = result.scalars().all()
        return [UserResponse.from_orm(user) for user in users]

    @staticmethod
    async def update_user(db: AsyncSession, user_id: int, user_data: UserUpdate) -> Optional[UserResponse]:
        result = await db.execute(select(User).where(User.u_id == user_id))
        user = result.scalars().first()
        if user:
            for key, value in user_data.dict(exclude_unset=True).items():
                setattr(user, key, value)
            await db.commit()
            await db.refresh(user)
            return UserResponse.from_orm(user)
        return None

    @staticmethod
    async def delete_user(db: AsyncSession, user_id: int) -> bool:
        result = await db.execute(select(User).where(User.u_id == user_id))
        user = result.scalars().first()
        if user:
            await db.delete(user)
            await db.commit()
            return True
        return False

    @staticmethod
    async def reply_action(db: AsyncSession, user_tg_id: int) -> None:
        # Обновляем поле recent_action у пользователя с указанным t_id
        await db.execute(
            update(User)
            .where(User.t_id == user_tg_id)
            .values(recent_action=datetime.now(tz=TIMEZONE))
        )
        await db.commit()

    @staticmethod
    async def in_ban_tg(db: AsyncSession, user_tg_id: int) -> None:
        result = await db.execute(
            select(User)
            .where(User.t_id == user_tg_id)
        )
        user = result.scalars().first()
        return UserResponse.model_validate(user).in_ban if user else None

    @staticmethod
    async def in_ban(db: AsyncSession, u_id: int) -> None:
        result = await db.execute(
            select(User)
            .where(User.u_id == u_id)
        )
        user = result.scalars().first()
        return UserResponse.model_validate(user).in_ban if user else None

    @staticmethod
    async def set_ban(db: AsyncSession, u_id: int, status: bool = True) -> None:
        await db.execute(
            update(User)
            .where(User.u_id == u_id)
            .values(in_ban=status)
        )
        await db.commit()

    @staticmethod
    async def recently_created_dialog(db: AsyncSession, t_id: int) -> bool:
        """
        Проверяем, что пользователь создал диалог меньше 10 минут назад.

        :param db: Сессия базы данных.
        :param t_id: ID пользователя в Telegram.
        :return: True, если диалог был создан меньше 10 минут назад, иначе False.
        """
        result = await db.execute(
            select(User)
            .options(selectinload(User.dialogues))
            .where(User.t_id == t_id)
        )
        user = result.scalars().first()
        if user is None:
            return False
        for d in user.dialogues:
            creation_time = d.creation_time
            if creation_time is None:
                continue
            if creation_time.tzinfo is None or creation_time.tzinfo.utcoffset(creation_time) is None:
                if hasattr(TIMEZONE, "localize"):
                    creation_time = TIMEZONE.localize(creation_time)
                else:
                    creation_time = creation_time.replace(tzinfo=TIMEZONE)
            if datetime.now(TIMEZONE) - creation_time < timedelta(minutes=10):
                return True
        return False

