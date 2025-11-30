# from aiogram.filters.state import StatesGroup, State
# from aiogram_dialog import ChatEvent
# from aiogram_dialog import DialogManager
# from aiogram_dialog.widgets.kbd import Select
#
# from bot.map.sourse import test_data
#
#
# class MapSG(StatesGroup):
#     main = State()
#     city = State()
#     url = State()
#
#
# async def get_main(**kwargs):
#     return {"all_city": [(key, key) for key in test_data]}
#
#
# async def get_city(**kwargs):
#     item_id = kwargs["aiogd_context"].dialog_data["item_id"]
#     print([(key, test_data[item_id][key]) for key in test_data[item_id]])
#     return {"all_city": [(key, test_data[item_id]) for key in test_data[item_id]]}
#
#
# async def get_url(**kwargs):
#     item_id = kwargs["aiogd_context"].dialog_data["item_id"]
#     street = kwargs["aiogd_context"].dialog_data["street"]
#     # print([(key, test_data[item_id][key]) for key in test_data[item_id]])
#     return {"street": street, "url": test_data[item_id][street]}
#
#
# async def btn_clc_select_city(c: ChatEvent, select: Select, dialog_manager: DialogManager, item_id: str):
#     # dialog_manager.dialog_data["item_id"] = item_id
#     dialog_manager.dialog_data["item_id"] = item_id
#     await dialog_manager.switch_to(MapSG.city)
#
#
# async def btn_clc_select_city_open_url(c: ChatEvent, select: Select, dialog_manager: DialogManager, item_id: str):
#     # dialog_manager.dialog_data["item_id"] = item_id
#     dialog_manager.dialog_data["street"] = item_id
#     # print(item_id, dialog_manager.dialog_data["item_id"])
#     await dialog_manager.switch_to(MapSG.url)
