# from operator import itemgetter
#
# from aiogram_dialog import Window
# from aiogram_dialog.widgets.kbd import (
#     SwitchTo, Select, Group, Url,
# )
# from aiogram_dialog.widgets.text import Const, Format
#
# from bot.map.dialog import MapSG, get_main, btn_clc_select_city, get_city, btn_clc_select_city_open_url, get_url
#
# w_main = Window(
#     Const("Выберите город из списка:"),
#     Group(
#         Select(
#             Format("{item[1]}"),
#             id="all_city",
#             on_click=btn_clc_select_city,
#             item_id_getter=itemgetter(0),
#             items="all_city",
#         ), width=1),
#     state=MapSG.main,
#     getter=get_main
# )
#
# w_city = Window(
#     Const("🆕 Новая персона: введите имя"),
#     Group(
#         Select(
#             Format("{item[0]}"),
#             id="btn_clc_select_city_open_url",
#             on_click=btn_clc_select_city_open_url,
#             item_id_getter=itemgetter(0),
#             items="all_city",
#         ), width=1),
#     SwitchTo(
#         Const("⏪ Назад"),
#         id="btn_bac",
#         state=MapSG.main,
#     ),
#     state=MapSG.city,
#     getter=get_city
# )
#
# w_url = Window(
#     Const("Выберете удобный способ просмотра пути до точки"),
#     Url(
#         text=Format("{street}"),
#         url=Format("{url}")
#     ),
#
#     SwitchTo(
#         Const("⏪ Назад"),
#         id="btn_bac",
#         state=MapSG.city,
#     ),
#     state=MapSG.url,
#     getter=get_url
# )
#
# window_map = (w_main, w_city, w_url)

from aiogram.filters.state import StatesGroup, State
from aiogram.types import CallbackQuery
from aiogram_dialog import DialogManager, Dialog
from aiogram_dialog import Window
from aiogram_dialog.widgets.kbd import Button
from aiogram_dialog.widgets.kbd import Url
from aiogram_dialog.widgets.text import Format, Const

from bot.settings import Env


class NearestOffice(StatesGroup):
    City = State()
    CityMoscow = State()
    CitySaintPetersburg = State()
    CitySmolensk = State()
    CityYartsevo = State()
    CityRoslavl = State()
    CityBorovichi = State()
    CityBryansk = State()
    CityGreat_Bows = State()
    CityVeliky_Novgorod = State()
    CityVyshny_Volochek = State()
    CityDyatkovo = State()
    CityZheleznogorsk = State()
    CityKlintsy = State()
    CityKursk = State()
    CityLivni = State()
    CityMtsensk = State()
    CityNovozybkov = State()
    CityEagle = State()
    CityPskov = State()
    CityRzhev = State()
    CityTver = State()


async def choose_city(callback: CallbackQuery, button: Button, manager: DialogManager):
    city = button.widget_id
    if city == "moscow":
        await manager.switch_to(NearestOffice.CityMoscow)
    elif city == "saint_petersburg":
        await manager.switch_to(NearestOffice.CitySaintPetersburg)
    elif city == "Smolensk":
        await manager.switch_to(NearestOffice.CitySmolensk)
    elif city == "Yartsevo":
        await manager.switch_to(NearestOffice.CityYartsevo)
    elif city == "Roslavl":
        await manager.switch_to(NearestOffice.CityRoslavl)
    elif city == "Borovichi":
        await manager.switch_to(NearestOffice.CityBorovichi)
    elif city == "Bryansk":
        await manager.switch_to(NearestOffice.CityBryansk)
    elif city == "Great_Bows":
        await manager.switch_to(NearestOffice.CityGreat_Bows)
    elif city == "Veliky_Novgorod":
        await manager.switch_to(NearestOffice.CityVeliky_Novgorod)
    elif city == "Vyshny_Volochek":
        await manager.switch_to(NearestOffice.CityVyshny_Volochek)
    elif city == "Dyatkovo":
        await manager.switch_to(NearestOffice.CityDyatkovo)
    elif city == "Zheleznogorsk":
        await manager.switch_to(NearestOffice.CityZheleznogorsk)
    elif city == "Klintsy":
        await manager.switch_to(NearestOffice.CityKlintsy)
    elif city == "Kursk":
        await manager.switch_to(NearestOffice.CityKursk)
    elif city == "Livni":
        await manager.switch_to(NearestOffice.CityLivni)
    elif city == "Mtsensk":
        await manager.switch_to(NearestOffice.CityMtsensk)
    elif city == "Novozybkov":
        await manager.switch_to(NearestOffice.CityNovozybkov)
    elif city == "Eagle":
        await manager.switch_to(NearestOffice.CityEagle)
    elif city == "Pskov":
        await manager.switch_to(NearestOffice.CityPskov)
    elif city == "Rzhev":
        await manager.switch_to(NearestOffice.CityRzhev)
    elif city == "Tver":
        await manager.switch_to(NearestOffice.CityTver)

    elif city == "back":
        await manager.switch_to(NearestOffice.City)


langs = {
    "nearest_office_description_main": "Выберите город из списка:",
    "nearest_office_description_moscow": "Выберите адрес в Москве:",
    "nearest_office_description_saint_petersburg": "Выберите адрес в Санкт-Петербурге:",

    "btn_back": "⏪ Назад",

    "set_dialogues": "Выберете диалог куда будут отправлятся сообщения",
    "change_dialogues": "Вы изменили диалог на {}.\n\nТеперь в течении часа ваши сообщения будут переправляться в чат к администраторам по этой теме",
    "forwarding_group": "Я переслал это сообщение",
    "non_working_working": "В данный момент специалисты отдыхают, но ответят на вашу заявку сразу же, как только вернутся на работу.",
    "forwarding_group_gold": "Ваш запрос обрабатывается, оценка займёт 5 минут",
    "forwarding_group_tech": "Ваш запрос обрабатывается, оценка займёт 5 минут",
    "forwarding_group_question": "Я переслал это сообщение администраторам",
    "topic_response": "Ответ по теме {}",
    "no_product_description": "⚠️ Я не могу отправить фотографии без описания товара",
    "error_stop": "⚠️ Неверный формат команды <code>/stop 10000</code>\nУказывайте цену в копейках",
    "stop_dialogue": "Вы остановили диалог"
}


async def get_btn_crypto(**kwargs):
    return {
        "description_main": langs["nearest_office_description_main"],
        "description_moscow": langs["nearest_office_description_moscow"],
        "description_saint_petersburg": langs["nearest_office_description_saint_petersburg"],

        "btn_address_moscow_1": langs["btn_address_moscow_1"],
        "btn_text_moscow_1": langs["btn_text_moscow_1"],
        "btn_address_saint_petersburg_1": langs["btn_address_saint_petersburg_1"],
        "btn_text_saint_petersburg_1": langs["btn_text_saint_petersburg_1"],
        "btn_address_saint_petersburg_2": langs["btn_address_saint_petersburg_2"],
        "btn_text_saint_petersburg_2": langs["btn_text_saint_petersburg_2"],

        "btn_back": langs["btn_back"],
    }


if Env.BOT_NAME == "lombard67bot":
    points = (
        Button(
            Format("Смоленск"),
            id="Smolensk",
            on_click=choose_city
        ),
        Button(
            Format("Ярцево"),
            id="Yartsevo",
            on_click=choose_city
        ),
        Button(
            Format("Рославль"),
            id="Roslavl",
            on_click=choose_city
        ),
    )
else:
    points = (Button(
        Format("Боровичи"),
        id="Borovichi",
        on_click=choose_city
    ),
              Button(
                  Format("Брянск"),
                  id="Bryansk",
                  on_click=choose_city
              ),
              Button(
                  Format("Великие Луки"),
                  id="Great_Bows",
                  on_click=choose_city
              ),
              Button(
                  Format("Великий Новгород"),
                  id="Veliky_Novgorod",
                  on_click=choose_city
              ),
              Button(
                  Format("Вышний Волочёк"),
                  id="Vyshny_Volochek",
                  on_click=choose_city
              ),
              Button(
                  Format("Дятьково"),
                  id="Dyatkovo",
                  on_click=choose_city
              ),
              Button(
                  Format("Железногорск"),
                  id="Zheleznogorsk",
                  on_click=choose_city
              ),
              Button(
                  Format("Клинцы"),
                  id="Klintsy",
                  on_click=choose_city
              ),
              Button(
                  Format("Курск"),
                  id="Kursk",
                  on_click=choose_city
              ),
              Button(
                  Format("Ливны"),
                  id="Livni",
                  on_click=choose_city
              ),
              Button(
                  Format("Мценск"),
                  id="Mtsensk",
                  on_click=choose_city
              ),
              Button(
                  Format("Новозыбков"),
                  id="Novozybkov",
                  on_click=choose_city
              ),
              Button(
                  Format("Орёл"),
                  id="Eagle",
                  on_click=choose_city
              ),
              Button(
                  Format("Псков"),
                  id="Pskov",
                  on_click=choose_city
              ),
              Button(
                  Format("Ржев"),
                  id="Rzhev",
                  on_click=choose_city
              ),
              Button(
                  Format("Тверь"),
                  id="Tver",
                  on_click=choose_city
              ))

window_map = Dialog(
    Window(
        Format("{description_main}"),
        *points,
        state=NearestOffice.City,
        getter=get_btn_crypto
    ),
    Window(
        Format("{description_moscow}"),
        Url(
            Format("{btn_text_moscow_1}"),
            Format("{btn_address_moscow_1}"),
        ),

        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityMoscow,
        getter=get_btn_crypto
    ),
    Window(
        Format("{description_saint_petersburg}"),
        Url(
            Format("{btn_text_saint_petersburg_1}"),
            Format("{btn_address_saint_petersburg_1}"),
        ),
        Url(
            Format("{btn_text_saint_petersburg_2}"),
            Format("{btn_address_saint_petersburg_2}"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CitySaintPetersburg,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Смоленске"),
        Url(
            Const("ул. Кирова, 2/57"),
            Const("https://yandex.ru/maps/org/pervy_broker/1037844125/?ll=32.023745%2C54.769892&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Url(
            Const("ул. Дзержинского, 9"),
            Const("https://yandex.ru/maps/org/pervy_broker/1132922294/?ll=32.045071%2C54.778731&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ),
        Url(
            Const("ул. Нормандия - Неман, 26"),
            Const("https://yandex.ru/maps/org/pervy_broker/1472879291/?ll=32.017493%2C54.779058&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Url(
            Const("пр-т Гагарина, 7"),
            Const("https://yandex.ru/maps/org/pervy_broker/225385329589/?ll=32.048350%2C54.775641&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Кловская, 42"),
            Const("https://yandex.ru/maps/org/pervy_broker/2560192090/?ll=32.005608%2C54.773647&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. П.Алексеева, 2/37"),
            Const("https://yandex.ru/maps/org/pervy_broker/1036570706/?ll=32.102633%2C54.760851&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул. Шевченко, 65"),
            Const("https://yandex.ru/maps/org/pervy_broker/1089389237/?ll=32.075605%2C54.775428&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11"),
        ), Url(
            Const("ул. М.Жукова, 9"),
            Const("https://yandex.ru/maps/org/pervy_broker/1237645264/?ll=32.054629%2C54.779058&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул. 25 Сентября, 35"),
            Const("https://yandex.ru/maps/org/pervy_broker/1138913860/?ll=32.078632%2C54.768454&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Кирова, 59"),
            Const("https://yandex.ru/maps/org/pervy_broker/1513238225/?ll=32.057225%2C54.769243&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул. Рыленкова, 13"),
            Const("https://yandex.ru/maps/org/pervy_broker/140463390991/?ll=32.091643%2C54.765966&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11"),
        ), Url(
            Const("ул. Лавочкина, 50"),
            Const("https://yandex.ru/maps/org/pervy_broker/1226550071/?ll=32.009120%2C54.803564&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Кашена, 1"),
            Const("https://yandex.ru/maps/org/pervy_broker/1438537570/?ll=32.046522%2C54.794994&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11"),
        ), Url(
            Const("ул. Автозаводская, 21"),
            Const("https://yandex.ru/maps/org/pervy_broker/1455672690/?ll=32.060855%2C54.818621&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Валентины Гризодубовой, 3"),
            Const("https://yandex.ru/maps/org/pervy_broker/5140650313/?ll=32.027706%2C54.808987&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Ново-Ленинградская, 11"),
            Const("https://yandex.ru/maps/org/pervy_broker/40874837561/?ll=32.049769%2C54.794938&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=12"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CitySmolensk,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Ярцево"),
        Url(
            Const('пр-т Металлургов, 21 (Т.Ц. "Куб")'),
            Const("https://yandex.ru/maps/org/pervy_broker/140294602428/?ll=32.726398%2C55.048039&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Url(
            Const("ул. Советская, 19 (Городской рынок)"),
            Const("https://yandex.ru/maps/org/pervy_broker/233454380532/?ll=32.690161%2C55.068767&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityYartsevo,
        getter=get_btn_crypto
    ), Window(
        Const("Выберите адрес в Рославле"),
        Url(
            Const("ул. Пролетарская, 47"),
            Const("https://yandex.ru/maps/org/pervy_broker/240771465088/?ll=32.857436%2C53.948003&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Url(
            Const("ул. Репина, 4/1"),
            Const("https://yandex.ru/maps/org/pervy_broker/61500341572/?ll=32.829471%2C53.944892&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityRoslavl,
        getter=get_btn_crypto
    ), Window(
        Const("Выберите адрес в Боровичи"),
        Url(
            Const("Ул. Подбельского, 6"),
            Const("https://yandex.ru/maps/org/roslombard/216235230937/?ll=33.912884%2C58.391082&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityBorovichi,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Брянске"),
        Url(
            Const("ул. Красноармейская, 148"),
            Const("https://yandex.ru/maps/org/roslombard/41623956953/?ll=34.335255%2C53.247642&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11"),
        ), Url(
            Const("Московский проспект, 15"),
            Const("https://yandex.ru/maps/org/roslombard/116988377797/?ll=34.400239%2C53.217985&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Горбатова, 2"),
            Const("https://yandex.ru/maps/org/roslombard/24699854030/?ll=34.326647%2C53.261065&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул. Никитина, 1"),
            Const("https://yandex.ru/maps/org/roslombard/27238611577/?ll=34.412438%2C53.261966&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("Московский пр-т, 1к1"),
            Const("https://yandex.ru/maps/org/roslombard/206452641044/?ll=34.393501%2C53.219198&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. 3 Интернационала, 1"),
            Const("https://yandex.ru/maps/org/roslombard/15068168084/?ll=34.307347%2C53.312958&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=12"),
        ), Url(
            Const("ул. Димитрова, 78"),
            Const("https://yandex.ru/maps/org/roslombard/40726802190/?ll=34.409697%2C53.264125&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул. Брянской Пролетарской Дивизии, 9"),
            Const("https://yandex.ru/maps/org/roslombard/48076457415/?ll=34.306409%2C53.300934&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityBryansk,
        getter=get_btn_crypto
    ), Window(
        Const("Выберите адрес в городе Великие Луки"),
        Url(
            Const("Октябрьский пр-т, 27"),
            Const("https://yandex.ru/maps/org/roslombard/209561871062/?ll=30.524520%2C56.343184&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Гражданская, 7Г"),
            Const("https://yandex.ru/maps/org/roslombard/48352030156/?ll=30.563259%2C56.348697&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=12"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityGreat_Bows,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Великом Новгороде"),
        Url(
            Const("ул. Кооперативная, 2/31"),
            Const("https://yandex.ru/maps/org/roslombard/16028625275/?ll=31.266683%2C58.534917&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=12"),
        ), Url(
            Const("ул. Б. Московская, 55"),
            Const("https://yandex.ru/maps/org/roslombard/158332503248/?ll=31.300772%2C58.539080&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("Воскресенский б-р, 6"),
            Const("https://yandex.ru/maps/org/roslombard/243985338732/?ll=31.258048%2C58.525738&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("пр-т Мира, 5"),
            Const("https://yandex.ru/maps/org/roslombard/140998304074/?ll=31.235716%2C58.541837&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Свободы, 27к1"),
            Const("https://yandex.ru/maps/org/roslombard/81894770350/?ll=31.228090%2C58.540964&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityVeliky_Novgorod,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в городе Вышний Волочёк"),
        Url(
            Const("Казанский пр-т, 101/78"),
            Const("https://yandex.ru/maps/org/roslombard/3776235992/?ll=34.560650%2C57.589413&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityVyshny_Volochek,
        getter=get_btn_crypto
    ),

    Window(
        Const("Выберите адрес в Дятьково"),
        Url(
            Const("ул. Ленина, 185а"),
            Const("https://yandex.ru/maps/org/roslombard/73639058323/?ll=34.332784%2C53.602815&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityDyatkovo,
        getter=get_btn_crypto
    ), Window(
        Const("Выберите адрес в Железногорске"),
        Url(
            Const("ул. Ленина, 48к1"),
            Const("https://yandex.ru/maps/org/roslombard/126970139313/?ll=35.353000%2C52.336810&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Url(
            Const("ул. Ленина, 62"),
            Const("https://yandex.ru/maps/org/roslombard/238391057155/?ll=35.346461%2C52.349073&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityZheleznogorsk,
        getter=get_btn_crypto
    )
    , Window(
        Const("Выберите адрес в Клинцы"),
        Url(
            Const("пр-т Ленина, 20"),
            Const("https://yandex.ru/maps/org/roslombard/127899328305/?ll=32.236825%2C52.753247&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Url(
            Const("ул. Калинина, 74"),
            Const("https://yandex.ru/maps/org/roslombard/185359205350/?ll=32.257146%2C52.756141&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityKlintsy,
        getter=get_btn_crypto
    ), Window(
        Const("Выберите адрес в Курске"),
        Url(
            Const("ул. Студенческая, 8а"),
            Const("https://yandex.ru/maps/org/roslombard/177274325606/?ll=36.144380%2C51.739497&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=12"),
        ), Url(
            Const("ул. Радищева, 115а"),
            Const("https://yandex.ru/maps/org/roslombard/63686031104/?ll=36.190344%2C51.749276&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул. Карла Маркса, 62/21"),
            Const("https://yandex.ru/maps/org/roslombard/116024208919/?ll=36.187176%2C51.758085&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11"),
        ), Url(
            Const("ул. Садовая, 13а"),
            Const("https://yandex.ru/maps/org/roslombard/139478196368/?ll=36.190410%2C51.742053&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("пр-т. Вячеслава Клыкова, 60"),
            Const("https://yandex.ru/maps/org/roslombard/91935640289/?ll=36.135648%2C51.719149&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityKursk,
        getter=get_btn_crypto
    ), Window(
        Const("Выберите адрес в Ливне"),
        Url(
            Const("ул. Капитана Филиппова, 47"),
            Const("https://yandex.ru/maps/org/roslombard/174443301995/?ll=37.604358%2C52.426116&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityLivni,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Мценске"),
        Url(
            Const("ул. Мира , 27"),
            Const("https://yandex.ru/maps/org/roslombard/38261357920/?ll=36.571952%2C53.280442&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityMtsensk,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Новозыбкове"),
        Url(
            Const("ул. Первомайская, 46"),
            Const("https://yandex.ru/maps/org/roslombard/98868994918/?ll=31.934686%2C52.531864&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityNovozybkov,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Орёле"),
        Url(
            Const("ул. Комсомольская, 53"),
            Const("https://yandex.ru/maps/org/roslombard/53122506776/?ll=36.064039%2C52.955729&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("пл. Мира, 5"),
            Const("https://yandex.ru/maps/org/roslombard/1758813760/?ll=36.077262%2C52.968204&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул. Металлургов, 24"),
            Const("https://yandex.ru/maps/org/roslombard/1738199793/?ll=36.143428%2C53.013295&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Максима Горького, 50"),
            Const("https://yandex.ru/maps/org/roslombard/165095892115/?ll=36.076575%2C52.979652&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул.Комсомольская, 356"),
            Const("https://yandex.ru/maps/org/roslombard/53122506776/?ll=36.064039%2C52.955729&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул.Комсомольская, 255"),
            Const("https://yandex.ru/maps/org/roslombard/91252120118/?ll=36.036798%2C52.933581&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Карачевское шоссе, 2"),
            Const("https://yandex.ru/maps/org/roslombard/240907768959/?ll=36.048314%2C52.941733&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityEagle,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Пскове"),
        Url(
            Const("ул. Яна Фабрициуса, 7"),
            Const("https://yandex.ru/maps/org/roslombard/184785474917/?ll=28.348976%2C57.806312&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ), Url(
            Const("ул. Коммунальная, 69"),
            Const("https://yandex.ru/maps/org/roslombard/112304900620/?ll=28.278511%2C57.815939&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11"),
        ), Url(
            Const("Рижский пр-т, 16"),
            Const("https://yandex.ru/maps/org/roslombard/81233554228/?ll=28.315938%2C57.817735&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityPskov,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Ржеве"),
        Url(
            Const("ул. Ленина, 12"),
            Const("https://yandex.ru/maps/org/roslombard/64986336939/?ll=34.329621%2C56.265012&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityRzhev,
        getter=get_btn_crypto
    ),
    Window(
        Const("Выберите адрес в Твери"),
        Url(
            Const("пр-т Калинина, 12"),
            Const("https://yandex.ru/maps/org/roslombard/216544812822/?ll=35.872443%2C56.855659&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Склизкова, 19/25"),
            Const("https://yandex.ru/maps/org/roslombard/13387223842/?ll=35.914582%2C56.841148&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("Октябрьский пр-т, 99"),
            Const("https://yandex.ru/maps/org/roslombard/216544812822/?ll=35.872443%2C56.855659&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("пр-т Ленина, 20"),
            Const("https://yandex.ru/maps/org/roslombard/197877365101/?ll=35.835315%2C56.850295&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"),
        ), Url(
            Const("ул. Горького, д. 61"),
            Const("https://yandex.ru/maps/org/roslombard/92566051739?utm_source=maps-reviews-widget&utm_medium=reviews&utm_content=org-name"),
        ),
        Button(
            Format("{btn_back}"),
            id="back",
            on_click=choose_city
        ),
        state=NearestOffice.CityTver,
        getter=get_btn_crypto
    )
)
