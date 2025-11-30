from aiogram import Dispatcher, Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from bot.admin_panel.statistics.handlers import register_handlers, send_news


def register_admin_statistics(dp: Dispatcher, bot: Bot) -> None:
    handlers = (
        register_handlers,
    )
    for handler in handlers:
        handler(dp)

    scheduler = AsyncIOScheduler(timezone='Europe/Moscow')
    scheduler.add_job(send_news, trigger="cron", hour=20, minute=0, second=0, kwargs={"bot": bot})
    scheduler.start()
