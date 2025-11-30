from bot.settings import Env

test_data = {
    "Москва": {
        "Летная": "https://stackoverflow.com/questions/7975556/how-can-i-start-postgresql-server-on-mac-os-x",
        "data": "https://www.infobip.com/?ysclid=m0xme7wrkv959811924"
    },
    "Саратов": {
        "Фрунзе": "https://translate.yandex.ru/?source_lang=ru&target_lang=en&text=город"
    }
}

if Env.BOT_NAME == "lombard67bot":
    test_data = {
        "Москва": {
            "Летная": "https://stackoverflow.com/questions/7975556/how-can-i-start-postgresql-server-on-mac-os-x",
            "data": "https://www.infobip.com/?ysclid=m0xme7wrkv959811924"
        },
        "Саратов": {
            "Фрунзе": "https://translate.yandex.ru/?source_lang=ru&target_lang=en&text=город"
        }
    }
elif Env.BOT_NAME == "ruslombardbot":
    test_data = {
        "Смоленск": {
            "ул. Кирова, 2/57": "https://yandex.ru/maps/org/pervy_broker/1037844125/?ll=32.023745%2C54.769892&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "ул. Дзержинского, 9": "https://yandex.ru/maps/org/pervy_broker/1132922294/?ll=32.045071%2C54.778731&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10",
            "ул. Нормандия - Неман, 26": "https://yandex.ru/maps/org/pervy_broker/1472879291/?ll=32.017493%2C54.779058&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "пр-т Гагарина, 7": "https://yandex.ru/maps/org/pervy_broker/225385329589/?ll=32.048350%2C54.775641&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "ул. Кловская, 42": "https://yandex.ru/maps/org/pervy_broker/2560192090/?ll=32.005608%2C54.773647&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "ул. П.Алексеева, 2/37": "https://yandex.ru/maps/org/pervy_broker/1036570706/?ll=32.102633%2C54.760851&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10",
            "ул. Шевченко, 65": "https://yandex.ru/maps/org/pervy_broker/1089389237/?ll=32.075605%2C54.775428&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11",
            "ул. М.Жукова, 9": "https://yandex.ru/maps/org/pervy_broker/1237645264/?ll=32.054629%2C54.779058&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10",
            "ул. 25 Сентября, 35": "https://yandex.ru/maps/org/pervy_broker/1138913860/?ll=32.078632%2C54.768454&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "ул. Кирова, 59": "https://yandex.ru/maps/org/pervy_broker/1513238225/?ll=32.057225%2C54.769243&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=10",
            "ул. Рыленкова, 13": "https://yandex.ru/maps/org/pervy_broker/140463390991/?ll=32.091643%2C54.765966&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11",
            "ул. Лавочкина, 50": "https://yandex.ru/maps/org/pervy_broker/1226550071/?ll=32.009120%2C54.803564&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "ул. Кашена, 1": "https://yandex.ru/maps/org/pervy_broker/1438537570/?ll=32.046522%2C54.794994&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=11",
            "ул. Автозаводская, 21": "https://yandex.ru/maps/org/pervy_broker/1455672690/?ll=32.060855%2C54.818621&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "ул. Валентины Гризодубовой, 3": "https://yandex.ru/maps/org/pervy_broker/5140650313/?ll=32.027706%2C54.808987&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "ул. Ново-Ленинградская, 11": "https://yandex.ru/maps/org/pervy_broker/40874837561/?ll=32.049769%2C54.794938&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=12",
        },
        "Ярцево": {
            'пр-т Металлургов, 21 (Т.Ц. "Куб")': "https://yandex.ru/maps/org/pervy_broker/140294602428/?ll=32.726398%2C55.048039&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "ул. Советская, 19 (Городской рынок)": "https://yandex.ru/maps/org/pervy_broker/233454380532/?ll=32.690161%2C55.068767&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"
        },
        "Рославль": {
            "ул. Пролетарская, 47": "https://yandex.ru/maps/org/pervy_broker/240771465088/?ll=32.857436%2C53.948003&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13",
            "ул. Репина, 4/1": "https://yandex.ru/maps/org/pervy_broker/61500341572/?ll=32.829471%2C53.944892&utm_content=org-name&utm_medium=reviews&utm_source=maps-reviews-widget&z=13"
        }
    }
