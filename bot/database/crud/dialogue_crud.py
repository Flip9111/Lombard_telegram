from datetime import datetime
from typing import List, Optional

from aiogram.types import Message
from sqlalchemy import update
from sqlalchemy.exc import NoResultFound, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from bot.database.crud.files_crud import FileCRUD
from bot.database.database import Dialogue, User, SessionLocal
from bot.database.schemas import DialogueCreate, DialogueUpdate, DialogueResponse, FileCreate
from bot.settings import TIMEZONE, Env


class DialogueCRUD:
    @staticmethod
    async def create_dialogue(db: AsyncSession, dialogue: DialogueCreate) -> Dialogue:
        try:
            new_dialogue = Dialogue(
                title=dialogue.title,
                topic=dialogue.topic,
                price=0,
                thread_id=dialogue.thread_id,
                creation_time=dialogue.creation_time or datetime.now(tz=TIMEZONE),
                is_active=False,  # Создаем его не активным чтобы потом активировать
                user_id=dialogue.user_id,
            )
            db.add(new_dialogue)
            await db.commit()  # Здесь может возникать ошибка уникальности
            await db.refresh(new_dialogue)
            return new_dialogue
        except IntegrityError as e:
            await db.rollback()
            if "duplicate key value violates unique constraint" in str(e):
                raise ValueError("Диалог с таким ключом уже существует.")
            raise

    @staticmethod
    async def get_dialogue_title_by_id(db: AsyncSession, dialogue_id: int) -> Optional[DialogueResponse]:
        # Выполняем запрос на получение диалога по его ID
        result = await db.execute(select(Dialogue).where(Dialogue.d_id == dialogue_id))
        dialogue = result.scalars().first()

        if dialogue:
            return dialogue.title
        return None

    @staticmethod
    async def get_dialogue_by_id(db: AsyncSession, dialogue_id: int) -> Optional[Dialogue]:
        result = await db.execute(select(Dialogue).where(Dialogue.d_id == dialogue_id))
        return result.scalars().first()

    @staticmethod
    async def get_all_dialogues(db: AsyncSession) -> List[DialogueResponse]:
        result = await db.execute(select(Dialogue))
        dialogues = result.scalars().all()
        return [DialogueResponse.from_orm(dialogue) for dialogue in dialogues]

    @staticmethod
    async def update_dialogue(db: AsyncSession, dialogue_id: int, dialogue_data: DialogueUpdate) -> Optional[
        DialogueResponse]:
        result = await db.execute(select(Dialogue).where(Dialogue.d_id == dialogue_id))
        dialogue = result.scalars().first()
        if dialogue:
            for key, value in dialogue_data.dict(exclude_unset=True).items():
                setattr(dialogue, key, value)
            await db.commit()
            await db.refresh(dialogue)
            return DialogueResponse.from_orm(dialogue)
        return None

    @staticmethod
    async def delete_dialogue(db: AsyncSession, dialogue_id: int) -> bool:
        result = await db.execute(select(Dialogue).where(Dialogue.d_id == dialogue_id))
        dialogue = result.scalars().first()
        if dialogue:
            await db.delete(dialogue)
            await db.commit()
            return True
        return False

    @staticmethod
    async def set_active_dialogue(db: AsyncSession, d_id: int) -> None:
        # Получаем диалог по его ID
        result = await db.execute(
            select(Dialogue).where(Dialogue.d_id == d_id)
        )
        dialogue = result.scalar_one_or_none()

        if dialogue is None:
            raise NoResultFound(f"Dialogue with ID {d_id} not found.")

        # Получаем ID пользователя, к которому привязан диалог
        user_id = dialogue.user_id

        # Деактивируем все диалоги пользователя
        await db.execute(
            update(Dialogue)
            .where(Dialogue.user_id == user_id)
            .values(is_active=False)
        )

        # Активируем указанный диалог
        await db.execute(
            update(Dialogue)
            .where(Dialogue.d_id == d_id)
            .values(is_active=True)
        )

        # Сохраняем изменения
        await db.commit()

    @staticmethod
    async def get_active_dialogue_tg_id(db: AsyncSession, user_tg_id: int) -> Dialogue:
        # Под запрос для получения user_id по user_tg_id
        stmt = (
            select(Dialogue)
            .join(User)
            .where(User.t_id == user_tg_id)
            .where(Dialogue.is_active == True)
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_all_dialogue_tg_id(db: AsyncSession, user_tg_id: int) -> List[Dialogue] | None:
        stmt = (
            select(Dialogue)
            .join(User)
            .where(User.t_id == user_tg_id)
        )
        result = await db.execute(stmt)
        active_dialogue = result.scalars().all()
        return active_dialogue

    @staticmethod
    async def get_all_dialogue_d_id(db: AsyncSession, d_id: int) -> Dialogue | None:
        stmt = (
            select(Dialogue)
            .where(Dialogue.d_id == d_id)
        )
        result = await db.execute(stmt)
        active_dialogue = result.scalars().first()
        return active_dialogue

    @staticmethod
    async def is_dialogue_exists(db: AsyncSession, thread_id: int) -> Dialogue | None:
        stmt = (
            select(Dialogue)
            .where(Dialogue.thread_id == thread_id)
        )
        result = await db.execute(stmt)
        active_dialogue = result.scalars().first()
        return active_dialogue

    @staticmethod
    async def get_dialogue_by_thread_id(db: AsyncSession, thread_id: int) -> Dialogue:
        stmt = (
            select(Dialogue)
            .join(User)
            .where(Dialogue.thread_id == thread_id)
        )
        result = await db.execute(stmt)
        active_dialogue = result.scalar_one_or_none()
        return active_dialogue

    @staticmethod
    async def stop(db: AsyncSession, thread_id: int, price: int) -> None:
        # Убедимся, что price является целым числом
        await db.execute(
            update(Dialogue)
            .where(Dialogue.thread_id == thread_id)
            .values(is_active=False, price=price)
        )
        await db.commit()  # Не забудьте зафиксировать изменения

    @staticmethod
    async def add_message_to_history(db: AsyncSession, dialogue_id: int, message: Message) -> None:
        result = await db.execute(select(Dialogue).where(Dialogue.d_id == dialogue_id))
        dialogue = result.scalars().first()
        if dialogue:
            timestamp = message.date.strftime('%d.%m.%Y %H:%M')
            user_id = message.from_user.id
            username = message.from_user.username or str(user_id)
            if message.caption is not None:
                media_type, file_id = get_content_from_media(message)
                async with SessionLocal() as session:
                    new_file = FileCreate(file_id=file_id, file_type=media_type)
                    created_file = await FileCRUD.create_file(session, new_file)
                content = f"{message.caption}\nhttps://t.me/{Env.BOT_NAME}?start=get_file_{created_file.f_id}"
            elif message.text:
                content = message.text
            else:
                media_type, file_id = get_content_from_media(message)
                async with SessionLocal() as session:
                    new_file = FileCreate(file_id=file_id, file_type=media_type)
                    created_file = await FileCRUD.create_file(session, new_file)
                content = f"https://t.me/{Env.BOT_NAME}?start=get_file_{created_file.f_id}"
            data = f"{username} | {timestamp}\n{content}"

            # Добавляем новое сообщение в историю
            if dialogue.history:
                dialogue.history += f"\n{data}"
            else:
                dialogue.history = data

            await db.commit()
            await db.refresh(dialogue)
        else:
            raise NoResultFound(f"Dialogue with ID {dialogue_id} not found.")

    @staticmethod
    async def get_dialogue_history(db: AsyncSession, dialogue_id: int) -> Optional[str]:
        result = await db.execute(select(Dialogue.history).where(Dialogue.d_id == dialogue_id))
        history = result.scalars().first()
        return history

    @staticmethod
    async def is_already_created(db: AsyncSession, title: str) -> bool:
        result = await db.execute(select(Dialogue).where(Dialogue.title == title))
        return result.scalars().first() is not None


def get_content_from_media(message) -> (str, str):
    if message.photo:
        media_type = 'photo'
        file_id = message.photo[-1].file_id
    elif message.video:
        media_type = 'video'
        file_id = message.video.file_id
    elif message.audio:
        media_type = 'audio'
        file_id = message.audio.file_id
    elif message.voice:
        media_type = 'voice'
        file_id = message.voice.file_id
    elif message.document:
        media_type = 'document'
        file_id = message.document.file_id
    elif message.video_note:
        media_type = 'video_note'
        file_id = message.video_note.file_id
    elif message.sticker:
        media_type = 'sticker'
        file_id = message.sticker.file_id
    elif message.animation:
        media_type = 'animation'
        file_id = message.animation.file_id
    else:
        media_type = 'unknown_media'
        file_id = 'N/A'

    return media_type, file_id
