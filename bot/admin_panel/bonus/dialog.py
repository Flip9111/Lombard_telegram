import loguru
from aiogram.filters.state import StatesGroup
from aiogram.fsm.state import State
from aiogram.types import Message
from aiogram_dialog import DialogManager
from aiogram_dialog.dialog import ChatEvent
from aiogram_dialog.widgets.input import ManagedTextInput, TextInput
from aiogram_dialog.widgets.kbd import Select

from bot.database.crud.bonus_crud import BonusCRUD
from bot.database.database import SessionLocal
from bot.database.schemas import BonusCreate


class BonusSG(StatesGroup):
    main = State()
    info = State()
    url = State()

    new_title = State()
    new_description = State()
    new_date = State()

    edit_title = State()
    edit_description = State()
    edit_date = State()
    remove = State()


async def get_main_sg(**kwargs):
    kwargs["aiogd_context"].dialog_data.clear()
    data = []
    async with SessionLocal() as session:
        for bonus in await BonusCRUD.get_all_bonuses(session):
            data.append((bonus.b_id, bonus.title))
    return {"all_bonus": data}


async def get_bonus_info(**kwargs):
    b_id = int(kwargs["aiogd_context"].dialog_data["bonus_id"])
    data = {}
    async with SessionLocal() as session:
        bonus = await BonusCRUD.get_bonus_by_id(session, b_id)
        active_bonus = await BonusCRUD.count_active_bonus(session, b_id)
        url = await BonusCRUD.get_url(b_id)
        data["title"] = bonus.title
        data["description"] = bonus.description
        data["validity_period"] = bonus.validity_period
        data["active_bonus"] = active_bonus
        data["url"] = url
    return data


async def btn_info_bonus(c: ChatEvent, select: Select, dialog_manager: DialogManager, item_id: str):
    dialog_manager.dialog_data["bonus_id"] = item_id
    await dialog_manager.switch_to(BonusSG.info)


async def close_menu_handler(c: ChatEvent, select: Select, dialog_manager: DialogManager):
    await dialog_manager.done()


async def change_info(event: Message, t: TextInput, dialog_manager: DialogManager, new_val: str = None):
    # print(dialog_manager["dialog_data"])
    c_id = int(dialog_manager.dialog_data["bonus_id"])
    async with SessionLocal() as session:
        await BonusCRUD.set(session, c_id, "title", dialog_manager._data["aiogd_context"].widget_data.get("edit_title"))
        await BonusCRUD.set(session, c_id, "description",
                            dialog_manager._data["aiogd_context"].widget_data.get("edit_description"))
        await BonusCRUD.set(session, c_id, "validity_period",
                            dialog_manager._data["aiogd_context"].widget_data.get("edit_date"))
    await dialog_manager.switch_to(BonusSG.info)


async def remove_bonus(c: ChatEvent, select: Select, dialog_manager: DialogManager):
    async with SessionLocal() as session:
        if await BonusCRUD.delete_bonus(session, int(dialog_manager.dialog_data["bonus_id"])):
            await c.answer("Получилось")
        else:
            await c.answer("Ошибка")
    await dialog_manager.switch_to(BonusSG.main)


async def input_new_bonus(event: Message, widget: ManagedTextInput, dialog_manager: DialogManager, new_val: str = None):
    await event.delete()
    # last_message_id = dialog_manager.middleware_data["aiogd_stack"].last_message_id
    # await event.bot.delete_message(event.from_user.id, last_message_id)
    if dialog_manager.middleware_data["aiogd_context"].state in [BonusSG.new_title, BonusSG.new_description]:
        loguru.logger.warning(3)
        s = str(dialog_manager.middleware_data["aiogd_context"].state.state.split(":")[-1])
        dialog_manager.dialog_data[s] = new_val
        await dialog_manager.next()
    else:
        data = dialog_manager.middleware_data["aiogd_context"].dialog_data
        async with SessionLocal() as session:
            new_bonus_data = BonusCreate(
                title=data.get("new_title"),
                description=data.get("new_description"),
                discount_percent=0,
                validity_period=new_val
            )
            new_bonus = await BonusCRUD.create_bonus(session, new_bonus_data)
        await event.answer("✅ Получилось")
        dialog_manager.dialog_data["bonus_id"] = new_bonus.b_id
        await dialog_manager.switch_to(BonusSG.info)
