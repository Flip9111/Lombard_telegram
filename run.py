import asyncio
import logging

from loguru import logger

from bot.main import start_bot

logger.add("bot/database/log.log",
           format="{time} {level} {message}",
           rotation="70 MB",
           compression="zip",
           diagnose=True)


# Класс-перехватчик перенаправляет стандартные логи в loguru
class InterceptHandler(logging.Handler):
    def emit(self, record):
        level = logger.level(record.levelname).name
        logger.log(level, record.getMessage())


logging.getLogger('aiogram').setLevel(logging.DEBUG)
logging.getLogger('aiogram').addHandler(InterceptHandler())
logging.getLogger('asyncio').setLevel(logging.DEBUG)
logging.getLogger('asyncio').addHandler(InterceptHandler())

if __name__ == '__main__':
    asyncio.run(start_bot())
