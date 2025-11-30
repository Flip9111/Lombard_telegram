import asyncio
import sys
from pathlib import Path
from typing import Tuple

from loguru import logger
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from bot.database.database import SessionLocal, User, EvaluationMessage


async def _update_users(session: AsyncSession) -> int:
    result = await session.execute(
        select(func.count()).select_from(User).where(User.role == "cashier")
    )
    affected = result.scalar_one()
    if affected:
        await session.execute(
            update(User)
            .where(User.role == "cashier")
            .values(role="operator")
        )
    return affected


async def _update_messages(session: AsyncSession) -> int:
    result = await session.execute(
        select(func.count()).select_from(EvaluationMessage).where(EvaluationMessage.sender_role == "cashier")
    )
    affected = result.scalar_one()
    if affected:
        await session.execute(
            update(EvaluationMessage)
            .where(EvaluationMessage.sender_role == "cashier")
            .values(sender_role="operator")
        )
    return affected


async def migrate() -> Tuple[int, int]:
    async with SessionLocal() as session:
        async with session.begin():
            updated_users = await _update_users(session)
            updated_messages = await _update_messages(session)
        return updated_users, updated_messages


async def main() -> None:
    users, messages = await migrate()
    logger.info("Migration complete: updated_roles={}, updated_messages={}", users, messages)


if __name__ == "__main__":
    asyncio.run(main())

