from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.database import EvaluationMessage


class EvaluationMessageCRUD:
    @staticmethod
    async def create_message(
        db: AsyncSession,
        session_id: int,
        sender_role: str,
        sender_tg_id: int,
        message_type: str,
        text: Optional[str] = None,
        file_id: Optional[str] = None,
    ) -> EvaluationMessage:
        message = EvaluationMessage(
            session_id=session_id,
            sender_role=sender_role,
            sender_tg_id=sender_tg_id,
            message_type=message_type,
            text=text,
            file_id=file_id,
        )
        db.add(message)
        await db.commit()
        await db.refresh(message)
        return message
    
    @staticmethod
    async def get_messages_by_session(
        db: AsyncSession,
        session_id: int,
    ) -> Sequence[EvaluationMessage]:
        """Получить все сообщения для сессии оценки"""
        stmt = select(EvaluationMessage).where(
            EvaluationMessage.session_id == session_id
        ).order_by(EvaluationMessage.created_at)
        result = await db.execute(stmt)
        return result.scalars().all()

