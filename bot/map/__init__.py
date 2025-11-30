from aiogram import Dispatcher
from aiogram_dialog import Dialog

from bot.map.handlers import register_handlers
from bot.map.dialog_2 import window_nearest_office
def register_map(dp: Dispatcher) -> None:
    handlers = (
        register_handlers,
    )
    for handler in handlers:
        handler(dp)

    dp.include_router(window_nearest_office)


