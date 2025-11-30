from aiogram import Dispatcher

from bot.admin_panel.send_mail.handlers import register_handlers


def register_admin_panel_send_mail(dp: Dispatcher) -> None:
    handlers = (
        register_handlers,
    )
    for handler in handlers:
        handler(dp)
