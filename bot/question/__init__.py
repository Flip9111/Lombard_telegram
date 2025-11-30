from aiogram import Dispatcher
from bot.question.handlers import register_handlers

def register_question(dp: Dispatcher) -> None:
    handlers = (
        register_handlers,
    )
    for handler in handlers:
        handler(dp)

