from aiogram import Dispatcher
from bot.forward.handlers import register_forward as register_forward_impl

def register_forward(dp: Dispatcher) -> None:
    register_forward_impl(dp)

