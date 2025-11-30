# bot/database/crud/bonus_crud.py
import asyncio
import string
from datetime import datetime
from typing import List, Optional

from flask import session
from sqlalchemy import update, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from bot.database.database import Bonus, UserBonus, SessionLocal
from bot.database.schemas import BonusCreate, BonusUpdate, BonusResponse
from bot.settings import TIMEZONE, Env

alphabet = string.ascii_lowercase


class BonusCRUD:
    @staticmethod
    async def create_bonus(db: AsyncSession, bonus: BonusCreate) -> BonusResponse:
        new_bonus = Bonus(**bonus.dict())
        db.add(new_bonus)
        await db.commit()
        await db.refresh(new_bonus)
        return BonusResponse.from_orm(new_bonus)

    @staticmethod
    async def get_bonus_by_id(db: AsyncSession, bonus_id: int) -> Optional[BonusResponse]:
        result = await db.execute(select(Bonus).where(Bonus.b_id == bonus_id))
        bonus = result.scalars().first()
        return BonusResponse.from_orm(bonus) if bonus else None

    @staticmethod
    async def get_all_bonuses(db: AsyncSession) -> List[BonusResponse]:
        result = await db.execute(select(Bonus))
        bonuses = result.scalars().all()
        return [BonusResponse.from_orm(bonus) for bonus in bonuses]

    @staticmethod
    async def update_bonus(db: AsyncSession, bonus_id: int, bonus_data: BonusUpdate) -> Optional[BonusResponse]:
        result = await db.execute(select(Bonus).where(Bonus.b_id == bonus_id))
        bonus = result.scalars().first()
        if bonus:
            for key, value in bonus_data.dict(exclude_unset=True).items():
                setattr(bonus, key, value)
            await db.commit()
            await db.refresh(bonus)
            return BonusResponse.from_orm(bonus)
        return None

    @staticmethod
    async def delete_bonus(db: AsyncSession, bonus_id: int) -> bool:
        result = await db.execute(select(Bonus).where(Bonus.b_id == bonus_id))
        bonus = result.scalars().first()
        if bonus:
            await db.delete(bonus)
            await db.commit()
            return True
        return False

    @staticmethod
    async def count_active_bonus(db: AsyncSession, bonus_id: int) -> int:
        current_time = datetime.now(TIMEZONE)

        # Запрос для подсчета пользователей с активным бонусом
        result = await db.execute(
            select(func.count(UserBonus.user_id))
            .where(
                UserBonus.bonus_id == bonus_id,
                UserBonus.is_used == False,
                (UserBonus.expiration_date == None) | (UserBonus.expiration_date > current_time)
            )
        )

        # Извлекаем количество из результата запроса
        active_user_count = result.scalar()
        return active_user_count if active_user_count is not None else 0

    @staticmethod
    async def set(db: AsyncSession, bonus_id: int, column: str, value: str) -> None:
        """
        Изменяет указанное поле бонуса по его идентификатору.

        :param db: Сессия базы данных (объект AsyncSession)
        :param bonus_id: Идентификатор бонуса, который нужно обновить
        :param column: Название столбца, которое нужно обновить
        :param value: Новое значение для указанного столбца
        :return: None
        """
        if value is None:
            return

        # Преобразуем значение, если обновляем `discount_percent` или `validity_period`
        if column in {"discount_percent", "validity_period"}:
            try:
                value = int(value)
            except ValueError:
                return

        stmt = (
            update(Bonus)
            .where(Bonus.b_id == bonus_id)
            .values({column: value})
        )

        await db.execute(stmt)
        await db.commit()

    @classmethod
    async def get_url(cls, d_id):
        if d_id > 675:
            raise "Достигнут придел в создании реф ссылок"
        base = len(alphabet)
        result = []
        for _ in range(2):
            result.append(alphabet[d_id % base])
            d_id //= base
        return f"https://t.me/{Env.BOT_NAME}?start=rs{''.join(reversed(result))}"

    @classmethod
    async def get_id_from_ref(cls, db: AsyncSession, ref: str) -> Optional[BonusResponse]:
        """Извлекает bonus_id из реферальной строки и возвращает объект бонуса."""
        try:
            if not ref.startswith("rs") or len(ref) != 4:
                raise ValueError("Неверный формат ссылки")
            code = ref[2:]
            base = len(alphabet)
            bonus_id = 0
            for char in code:
                bonus_id = bonus_id * base + alphabet.index(char)
            return await cls.get_bonus_by_id(db, bonus_id)
        except (IndexError, ValueError) as e:
            raise ValueError("Неверный формат ссылки") from e


async def main():
    for i in range(1, 15):
        url = await BonusCRUD.get_url(i)
        # async with SessionLocal() as session:
        #     id = await BonusCRUD.get_id_from_url(session, url)
        # print(id, url)


if __name__ == '__main__':
    asyncio.run(main())
