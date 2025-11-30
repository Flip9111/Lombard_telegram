from dataclasses import dataclass, field
from typing import Any, List

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.admin_panel import handlers as admin_handlers
from bot.database.database import User
from bot.database.crud.user_crud import UserCRUD
from bot.database.schemas import UserCreate
from bot.settings import Env


@pytest_asyncio.fixture()
async def admin_session(session_factory, monkeypatch) -> AsyncSession:
    monkeypatch.setattr(admin_handlers, "SessionLocal", session_factory)
    async with session_factory() as session:
        yield session


@pytest.fixture(autouse=True)
def allow_admin(monkeypatch):
    async def _is_admin(_: int) -> bool:
        return True

    monkeypatch.setattr(admin_handlers, "is_admin", _is_admin)


@pytest.fixture(autouse=True)
def patch_admin_ids(monkeypatch):
    monkeypatch.setattr(admin_handlers.Env, "ADMIN_IDS_L", "123456")
    monkeypatch.setattr(Env, "ADMIN_IDS_L", "123456")


@dataclass
class DummyUser:
    id: int


@dataclass
class DummyMessage:
    text: str
    from_user: DummyUser
    replies: List[str] = field(default_factory=list)
    reply_kwargs: List[dict[str, Any]] = field(default_factory=list)

    async def answer(self, text: str, **kwargs) -> None:  # noqa: D401
        self.replies.append(text)
        self.reply_kwargs.append(kwargs)


@pytest.mark.asyncio
async def test_cmd_set_role_updates_user(admin_session: AsyncSession):
    user = User(
        t_id=777001,
        username="tester",
        first_name="Tester",
        last_name=None,
        role="user",
        operations_done=0,
        in_ban=False,
    )
    admin_session.add(user)
    await admin_session.commit()

    msg = DummyMessage(text="/set_role 777001 admin", from_user=DummyUser(id=123456))

    await admin_handlers.cmd_set_role(msg)

    admin_session.expire_all()
    refreshed = await admin_session.execute(select(User).where(User.t_id == 777001))
    updated_user = refreshed.scalars().first()

    assert updated_user.role == "admin"
    assert any("обновлена" in reply for reply in msg.replies)


@pytest.mark.asyncio
async def test_cmd_set_name_updates_fields(admin_session: AsyncSession):
    user = User(
        t_id=777002,
        username="tester2",
        first_name="Old",
        last_name="Name",
        role="user",
        operations_done=0,
        in_ban=False,
    )
    admin_session.add(user)
    await admin_session.commit()

    msg = DummyMessage(text="/set_name 777002 NewName LastName", from_user=DummyUser(id=123456))

    await admin_handlers.cmd_set_name(msg)

    await admin_session.refresh(user)
    refreshed = await admin_session.get(User, user.u_id)
    assert refreshed.first_name == "NewName"
    assert refreshed.last_name == "LastName"
    assert any("обновлено" in reply for reply in msg.replies)


@pytest.mark.asyncio
async def test_cmd_list_users_returns_paginated_output(admin_session: AsyncSession):
    for index in range(55):
        data = UserCreate(
            t_id=880000 + index,
            username=f"user{index}",
            first_name=f"User{index}",
            last_name=None,
        )
        await UserCRUD.create_user(admin_session, data)

    msg = DummyMessage(text="/list_users", from_user=DummyUser(id=123456))

    await admin_handlers.cmd_list_users(msg)

    assert msg.replies, "Команда должна вернуть хотя бы один ответ"
    first_response = msg.replies[0]
    assert "Страница 1/2" in first_response
    first_markup = msg.reply_kwargs[0].get("reply_markup")
    assert first_markup is not None, "Должна быть сформирована клавиатура с пользователями"
    # 25 рядов пользователей + один ряд навигации
    assert len(first_markup.inline_keyboard) == 26

    msg_page_2 = DummyMessage(text="/list_users 2", from_user=DummyUser(id=123456))
    await admin_handlers.cmd_list_users(msg_page_2)

    assert any("Страница 2" in reply for reply in msg_page_2.replies)

