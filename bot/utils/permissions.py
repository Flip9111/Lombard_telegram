from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.settings import Env


async def is_admin(user_tg_id: int) -> bool:
    if user_tg_id in Env.ADMIN_IDS:
        return True

    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, user_tg_id)
        return bool(user and user.role == "admin")

