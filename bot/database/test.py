import asyncio
from datetime import datetime, timedelta

from bot.database.crud.bonus_crud import BonusCRUD
from bot.database.crud.user_bonus_crud import UserBonusCRUD
from bot.database.database import SessionLocal
from bot.database.schemas import UserBonusCreate, UserBonusUpdate
from bot.settings import TIMEZONE


async def main():
    async with SessionLocal() as db:
        # Создание нового бонуса для пользователя
        pass
        # new_user_bonus_data = UserBonusCreate(
        #     user_id=109,
        #     bonus_id=9
        # )
        # new_user_bonus = await UserBonusCRUD.create_user_bonus(db, new_user_bonus_data)
        # print("Создан пользовательский бонус:", new_user_bonus)
        #
        # # Получение бонуса пользователя по ID
        # user_bonus = await UserBonusCRUD.get_user_bonus_by_id(db, user_bonus_id=1)
        # print("Полученный пользовательский бонус:", user_bonus)
        #
        # # Получение всех пользовательских бонусов
        # all_user_bonuses = await UserBonusCRUD.get_all_user_bonuses(db)
        # print("Все пользовательские бонусы:", all_user_bonuses)

        is_deleted = await UserBonusCRUD.delete_user_bonus(db, user_bonus_id=1)
        print("Пользовательский бонус удален:", is_deleted)


if __name__ == "__main__":
    asyncio.run(main())
