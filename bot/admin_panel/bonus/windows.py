import operator

from aiogram_dialog import Window
from aiogram_dialog.widgets.input import TextInput
from aiogram_dialog.widgets.kbd import (
    SwitchTo, Group, Select, Button,
)
from aiogram_dialog.widgets.text import Const, Format

from bot.admin_panel.bonus.dialog import BonusSG, input_new_bonus, get_main_sg, btn_info_bonus, get_bonus_info, \
    change_info, remove_bonus, close_menu_handler

BTN_CANCEL = SwitchTo(
    Const("⏹️ Отменить создание"),
    id="btn_cancel",
    state=BonusSG.main,
)

CANCEL_EDIT = SwitchTo(
    Const("↩️ Отменить редактирование"),
    id="cnl_edt",
    state=BonusSG.info,
)

BTN_TO_MAIN = SwitchTo(
    Const("⏮️ В главное меню"),
    id="btn_cancel",
    state=BonusSG.main,
)

w_main = Window(
    Const("Бонусы:"),
    Group(
        Select(
            Format("{item[1]}"),
            id="info",
            on_click=btn_info_bonus,
            item_id_getter=operator.itemgetter(0),
            items="all_bonus",
        ),

        SwitchTo(
            Format("🆕 добавить счетчик"),
            id="new_bonus",
            state=BonusSG.new_title
        ),
        width=1),
    Button(
        Format("🚫 Закрыть меню"),
        id="close_menu",

        on_click=close_menu_handler,
    ),
    state=BonusSG.main,
    getter=get_main_sg,
)

w_info = Window(
    Format("""Название {title}
Описание: {description}
Кол-во дней действия: {validity_period}
Кол-во активных акций: {active_bonus}"""),
    SwitchTo(
        Const("✍️ Название"),
        state=BonusSG.edit_title, id="to_edit_title",
    ),
    SwitchTo(
        Const("✍️ Описание"),
        state=BonusSG.edit_description, id="to_edit_description",
    ),
    SwitchTo(
        Const("✍️ Дата"),
        state=BonusSG.edit_date, id="to_edit_date",
    ),
    SwitchTo(
        Const("❌ Удалить бонус"),
        state=BonusSG.remove, id="to_remove",
    ),
    SwitchTo(
        Const("🔗 Ссылка"),
        state=BonusSG.url, id="to_url",
    ),
    BTN_TO_MAIN,
    state=BonusSG.info,
    getter=get_bonus_info,
)

w_edit_title = Window(
    Const("✍️ Введите новое <b>название</b>"),
    TextInput(id="edit_title", on_success=change_info),
    CANCEL_EDIT,
    state=BonusSG.edit_title
)

w_edit_description = Window(
    Const("✍️ Введите новое <b>описание</b>"),
    TextInput(id="edit_description", on_success=change_info),
    CANCEL_EDIT,
    state=BonusSG.edit_description
)

w_edit_date = Window(
    Const("✍️ Введите новое значение <b>даты</b>"),
    TextInput(id="edit_date", on_success=change_info),
    CANCEL_EDIT,
    state=BonusSG.edit_date
)

w_new_title = Window(
    Const("🆕 Новый бонус:\nBведите заголовок"),
    TextInput(id="new_title", on_success=input_new_bonus),
    BTN_CANCEL,
    state=BonusSG.new_title,
)

w_new_description = Window(
    Const("🆕 Новый бонус:\nВведите описание"),
    TextInput(id="new_description", on_success=input_new_bonus),
    BTN_CANCEL,
    state=BonusSG.new_description,
)

w_new_date = Window(
    Const("🆕 Новый бонус:\nВведите сколько дней будет действовать акция (например 7)"),
    TextInput(id="new_date", on_success=input_new_bonus),
    BTN_CANCEL,
    state=BonusSG.new_date,
)

w_remove = Window(
    Format("В удалить акцию в всех ({active_bonus}) пользователей\n\n<b>Вы уверены?</b>"),
    SwitchTo(Const("❌ Нет"), id="none", state=BonusSG.info),
    Button(Const("✅ да"), id="yes", on_click=remove_bonus),
    state=BonusSG.remove,
    getter=get_bonus_info
)

w_url = Window(
    Format("Нажмите чтобы скопировать: <code>{url}</code>"),
    SwitchTo(Const("⏪ Назад"), id="none", state=BonusSG.info),
    state=BonusSG.url,
    getter=get_bonus_info
)

window_bonus = (w_main, w_info, w_url,
                w_new_title, w_new_description, w_new_date,

                w_edit_title, w_edit_description, w_edit_date, w_remove
                )
