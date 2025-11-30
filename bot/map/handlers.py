from aiogram import Dispatcher
from aiogram import F
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from aiogram_dialog import StartMode, DialogManager

from bot.map.dialog_2 import NearestOffice
from bot.settings import CALL_CMD_NEAREST_OFFICE


def register_handlers(dp: Dispatcher):
    dp.message.register(show_nemu_map, F.text == CALL_CMD_NEAREST_OFFICE)


async def show_nemu_map(msg: Message, state: FSMContext, dialog_manager: DialogManager) -> None:
    await state.clear()
    await dialog_manager.start(NearestOffice.City, mode=StartMode.RESET_STACK)
