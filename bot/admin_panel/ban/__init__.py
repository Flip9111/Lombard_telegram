from aiogram import Dispatcher
from bot.admin_panel.ban.handlers import register_handlers


def register_admin_panel_ban(dp: Dispatcher) -> None:
    handlers = (
        register_handlers,
    )
    for handler in handlers:
        handler(dp)
