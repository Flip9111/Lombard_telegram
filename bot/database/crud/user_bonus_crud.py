# bot/database/crud/user_bonus_crud.py
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from bot.database.database import UserBonus, Bonus
from bot.database.schemas import UserBonusCreate, UserBonusUpdate, UserBonusResponse
from bot.settings import TIMEZONE


class UserBonusCRUD:
    @staticmethod
    async def create_user_bonus(db: AsyncSession, user_bonus_data: UserBonusCreate) -> Optional[UserBonusResponse]:
        # Получаем данные о бонусе из базы данных
        result = await db.execute(select(Bonus).where(Bonus.b_id == user_bonus_data.bonus_id))
        bonus = result.scalars().first()

        if not bonus:
            # Если бонус не найден, возвращаем None или выбрасываем исключение
            return None

        # Устанавливаем `issue_date` на текущее время и `expiration_date` на основе периода действия бонуса
        issue_date = datetime.now(TIMEZONE)
        expiration_date = issue_date + timedelta(days=bonus.validity_period) if bonus.validity_period else None

        # Создаем объект UserBonus с заполненными данными
        new_user_bonus = UserBonus(
            user_id=user_bonus_data.user_id,
            bonus_id=user_bonus_data.bonus_id,
            issue_date=issue_date,
            expiration_date=expiration_date,
            is_used=False
        )

        # Добавляем и сохраняем в базе данных
        db.add(new_user_bonus)
        await db.commit()
        await db.refresh(new_user_bonus)

        return UserBonusResponse.from_orm(new_user_bonus)

    @staticmethod
    async def get_user_bonus_by_id(db: AsyncSession, user_bonus_id: int) -> Optional[UserBonusResponse]:
        result = await db.execute(select(UserBonus).where(UserBonus.ub_id == user_bonus_id))
        user_bonus = result.scalars().first()
        return UserBonusResponse.from_orm(user_bonus) if user_bonus else None

    @staticmethod
    async def has_bonus(db: AsyncSession, user_id: int, bonus_id: int) -> bool:
        """
        Проверяет, есть ли у пользователя бонус с заданным bonus_id.

        :param db: Сессия базы данных (объект AsyncSession)
        :param user_id: Идентификатор пользователя
        :param bonus_id: Идентификатор бонуса
        :return: True, если бонус существует, иначе False
        """
        result = await db.execute(
            select(UserBonus)
            .where(UserBonus.user_id == user_id, UserBonus.bonus_id == bonus_id)
        )
        bonus_exists = result.scalars().first()
        return bonus_exists is not None

    @staticmethod
    async def get_all_user_bonuses(db: AsyncSession) -> List[UserBonusResponse]:
        result = await db.execute(select(UserBonus))
        user_bonuses = result.scalars().all()
        return [UserBonusResponse.from_orm(user_bonus) for user_bonus in user_bonuses]

    @staticmethod
    async def update_user_bonus(db: AsyncSession, user_bonus_id: int, user_bonus_data: UserBonusUpdate) -> Optional[
        UserBonusResponse]:
        result = await db.execute(select(UserBonus).where(UserBonus.ub_id == user_bonus_id))
        user_bonus = result.scalars().first()
        if user_bonus:
            for key, value in user_bonus_data.dict(exclude_unset=True).items():
                setattr(user_bonus, key, value)
            await db.commit()
            await db.refresh(user_bonus)
            return UserBonusResponse.from_orm(user_bonus)
        return None

    @staticmethod
    async def delete_user_bonus(db: AsyncSession, user_bonus_id: int) -> bool:
        result = await db.execute(select(UserBonus).where(UserBonus.ub_id == user_bonus_id))
        user_bonus = result.scalars().first()
        if user_bonus:
            await db.delete(user_bonus)
            await db.commit()
            return True
        return False

    @staticmethod
    def get_active_bonuses_string_for_user(db, user_id: int) -> str:
        current_time = datetime.now(TIMEZONE)
        result = db.execute(
            select(UserBonus)
            .join(Bonus, Bonus.b_id == UserBonus.bonus_id)
            .where(
                UserBonus.user_id == user_id,
                UserBonus.is_used == False,
                (UserBonus.expiration_date == None) | (UserBonus.expiration_date > current_time)
            )
        )

        active_bonuses = result.scalars().all()
        if not active_bonuses:
            return "У вас нет активных предложений."
        bonuses_str = f"У вас есть {len(active_bonuses)} предложения:\n"
        for idx, user_bonus in enumerate(active_bonuses, 1):
            bonus = user_bonus.bonus  # доступ к бонусу через связь
            expiration_date = user_bonus.expiration_date.strftime("%d.%m.%Y") if user_bonus.expiration_date \
                else "Без срока"
            description_suffix = ""
            if bonus.description and bonus.description != ".":
                description_suffix = f" ({bonus.description})"
            bonuses_str += f"  • {bonus.title}{description_suffix} до {expiration_date}\n"

        return bonuses_str.strip()
