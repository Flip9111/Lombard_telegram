import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.database import User
from bot.database.schemas import UserCreate
from bot.database.crud.user_crud import UserCRUD
from bot.settings import Env


@pytest.fixture(autouse=True)
def admin_ids(monkeypatch):
    monkeypatch.setattr(Env, "ADMIN_IDS_L", "999001 999002")


@pytest.mark.asyncio
async def test_create_user_assigns_admin_role(db_session: AsyncSession):
    data = UserCreate(
        t_id=999001,
        username="admin_user",
        first_name="Admin",
        last_name=None,
    )

    await UserCRUD.create_user(db_session, data)

    result = await db_session.execute(select(User).where(User.t_id == 999001))
    user = result.scalars().first()

    assert user is not None
    assert user.role == "admin"


@pytest.mark.asyncio
async def test_fetch_user_promotes_to_admin(db_session: AsyncSession):
    user = User(
        t_id=999002,
        username="plain_user",
        first_name="Plain",
        last_name=None,
        connection_time=None,
        operations_done=0,
        recent_action=None,
        in_ban=False,
        role="user",
    )
    db_session.add(user)
    await db_session.commit()

    fetched = await UserCRUD.fetch_user_by_tg_id(db_session, 999002)

    assert fetched is not None
    assert fetched.role == "admin"

    refreshed = await db_session.get(User, fetched.u_id)
    assert refreshed.role == "admin"

