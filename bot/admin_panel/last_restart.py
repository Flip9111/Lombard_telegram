from datetime import datetime

from aiogram import Dispatcher
from aiogram.types import Message
from aiogram.filters import Command
last_restart = datetime.now()

def register_last_restart(dp: Dispatcher) -> None:
    dp.message.register(send_last_restart, Command("info_s"))



async def send_last_restart(msg: Message) -> None:
    await msg.answer(f"Запуск был {last_restart}")
