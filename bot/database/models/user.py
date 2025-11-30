from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.database.schemas import UserCreate


async def add_user(user_c: UserCreate) -> None:
    async with SessionLocal() as session:
        await UserCRUD.create_user(session, user_c)


class User:
    def __init__(self, user_id: int):
        self.u_id = user_id

    async def is_new(self):
        """
        Пользовался ли user ботом или заблокировал
        :return: True - да, False - нет
        """
        try:

            return not db.get_user_data(self.u_id, "u_id")[0][0] == self.u_id
        except Exception:
            return True
