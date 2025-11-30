from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List, Optional
from bot.database.database import Shortcut
from bot.database.schemas import ShortcutCreate, ShortcutUpdate, ShortcutResponse

class ShortcutCRUD:
    @staticmethod
    async def create_shortcut(db: AsyncSession, shortcut: ShortcutCreate) -> ShortcutResponse:
        new_shortcut = Shortcut(**shortcut.dict())
        db.add(new_shortcut)
        await db.commit()
        await db.refresh(new_shortcut)
        return ShortcutResponse.from_orm(new_shortcut)

    @staticmethod
    async def get_shortcut_by_id(db: AsyncSession, shortcut_id: int) -> Optional[ShortcutResponse]:
        result = await db.execute(select(Shortcut).where(Shortcut.s_id == shortcut_id))
        shortcut = result.scalars().first()
        return ShortcutResponse.from_orm(shortcut) if shortcut else None

    @staticmethod
    async def get_all_shortcuts(db: AsyncSession) -> List[ShortcutResponse]:
        result = await db.execute(select(Shortcut))
        shortcuts = result.scalars().all()
        return [ShortcutResponse.from_orm(shortcut) for shortcut in shortcuts]

    @staticmethod
    async def update_shortcut(db: AsyncSession, shortcut_id: int, shortcut_data: ShortcutUpdate) -> Optional[ShortcutResponse]:
        result = await db.execute(select(Shortcut).where(Shortcut.s_id == shortcut_id))
        shortcut = result.scalars().first()
        if shortcut:
            for key, value in shortcut_data.dict(exclude_unset=True).items():
                setattr(shortcut, key, value)
            await db.commit()
            await db.refresh(shortcut)
            return ShortcutResponse.from_orm(shortcut)
        return None

    @staticmethod
    async def delete_shortcut(db: AsyncSession, shortcut_id: int) -> bool:
        result = await db.execute(select(Shortcut).where(Shortcut.s_id == shortcut_id))
        shortcut = result.scalars().first()
        if shortcut:
            await db.delete(shortcut)
            await db.commit()
            return True
        return False
