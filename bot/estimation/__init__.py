from aiogram import Dispatcher
from bot.estimation.handlers import register_handlers

def register_estimation(dp: Dispatcher) -> None:
    handlers = (
        register_handlers,
    )
    for handler in handlers:
        handler(dp)

