from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from bot.database.database import File
from bot.database.schemas import FileCreate, FileUpdate, FileResponse

class FileCRUD:
    @staticmethod
    async def create_file(db: AsyncSession, file: FileCreate) -> FileResponse:
        new_file = File(**file.dict())
        db.add(new_file)
        await db.commit()
        await db.refresh(new_file)
        return FileResponse.from_orm(new_file)

    @staticmethod
    async def get_file_by_id(db: AsyncSession, file_id: int) -> Optional[FileResponse]:
        result = await db.execute(select(File).where(File.f_id == file_id))
        file = result.scalars().first()
        return FileResponse.from_orm(file) if file else None

    @staticmethod
    async def get_all_files(db: AsyncSession) -> List[FileResponse]:
        result = await db.execute(select(File))
        files = result.scalars().all()
        return [FileResponse.from_orm(file) for file in files]

    @staticmethod
    async def update_file(db: AsyncSession, file_id: int, file_data: FileUpdate) -> Optional[FileResponse]:
        result = await db.execute(select(File).where(File.f_id == file_id))
        file = result.scalars().first()
        if file:
            for key, value in file_data.dict(exclude_unset=True).items():
                setattr(file, key, value)
            await db.commit()
            await db.refresh(file)
            return FileResponse.from_orm(file)
        return None

    @staticmethod
    async def delete_file(db: AsyncSession, file_id: int) -> bool:
        result = await db.execute(select(File).where(File.f_id == file_id))
        file = result.scalars().first()
        if file:
            await db.delete(file)
            await db.commit()
            return True
        return False
