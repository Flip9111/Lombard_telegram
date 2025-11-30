from aiogram import Dispatcher
from aiogram_dialog import Dialog

from bot.admin_panel.bonus.handlers import register_handlers
from bot.admin_panel.bonus.windows import window_bonus


def register_bonus(dp: Dispatcher) -> None:
    handlers = (
        register_handlers,
    )
    for handler in handlers:
        handler(dp)

    dp.include_router(Dialog(*window_bonus))
