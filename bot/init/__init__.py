from aiogram import Dispatcher
from bot.init.handlers import register_handlers

def register_init(dp: Dispatcher) -> None:
    handlers = (
        register_handlers,
    )
    for handler in handlers:
        handler(dp)

