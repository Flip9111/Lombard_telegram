from typing import Callable, Dict, Any, Awaitable

import loguru
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal


class ReplyAction(BaseMiddleware):
    async def __call__(
            self,
            handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
            event: TelegramObject,
            data: Dict[str, Any]
    ) -> Any:
        try:
            if event.message is not None and event.message.chat.type == "private":
                async with SessionLocal() as db:
                    await UserCRUD.reply_action(db, event.message.chat.id)
        except Exception as exc:
            loguru.logger.exception(f"Не получилось обновить время у {event.message.chat.id}: {exc}")
        return await handler(event, data)
