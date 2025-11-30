# Обзор проекта Lombard Telegram Bot

## Точки входа
- `run.py` — конфигурирует логирование через `loguru` и запускает асинхронный цикл бота.
- `bot/main.py` — собирает `Dispatcher`, подключает все обработчики, middleware и запускает `start_polling`.
- `bot/settings.py` — грузит переменные окружения, вычисляет вспомогательные URL (Postgres/Redis) и хранит часто используемые константы клавиатуры.

## Клиентские сценарии (`bot/`)
- `init/handlers.py` — обработка `/start` и `/cancel`, создание пользователя и показ главного меню.
- `estimation/handlers.py` — диалог по оценке золота/техники, создание обращений в тематических чатах.
- `question/handlers.py` — сценарий «задать вопрос», быстрые ответы и создание новых тем в чате поддержки.
- `forward/handlers.py` — маршрутизация сообщений между пользователями и администраторами, выбор активного диалога.
- `evaluation_chat/handlers.py` — сценарий анонимной связи оператора и оценщика, заявка и переписка логируются в `evaluation_messages`.
- `map/` (`dialog.py`, `dialog_2.py`, `windows.py`) — диалоговые окна aiogram-dialog для подбора ближайшего офиса.
- `filters/reply_action.py` — middleware, обновляющее время последнего действия пользователя.
- `estimation/`, `question/`, `map/`, `forward/`, `init/`, `bonus/` и другие подпакеты содержат собственные FSM-состояния и вспомогательные функции.

## Админ-панель (`bot/admin_panel/`)
- `handlers.py` — команды рассылки, управление диалогами и служебные команды:
  - `/set_role <tg_id> <role>` — назначение роли (`user`, `operator`, `evaluator`, `admin`)
  - `/set_name <tg_id> <имя [фамилия]>` — изменение имени/фамилии в базе
  - `/list_users [page]` — просмотр пользователей с пагинацией (по 50 записей)
- `ban/handlers.py` — команды `/ban` и `/unban`, работающие по ID топика.
- `bonus/` — сценарии выдачи и просмотра бонусов, диалоги aiogram-dialog и обработка deep-link.
- `send_mail/` — генерация отчётов по диалогам и выдача сохранённых файлов через глубокие ссылки.
- `shortcuts/handlers.py` — CRUD «быстрых ответов» и отправка шаблонов пользователям.
- `statistics/handlers.py` — сбор агрегированной статистики и рассылка сводок.
- `last_restart.py` — уведомление о перезапуске бота (используется при старте).

## База данных (`bot/database/`)
- `database.py` — инициализация `AsyncEngine` (PostgreSQL), описание ORM-моделей и функция `init_db`.
- `schemas.py` — Pydantic-схемы для валидации входных данных и ответов CRUD.
- `crud/` — асинхронные сервисы работы с сущностями (`UserCRUD`, `DialogueCRUD`, `BonusCRUD` и др.).
- `models/` — альтернативные SQLAlchemy-модели (используются миграциями Alembic).
- `migration/` и `database/bot/database/migrations/` — шаблоны и скрипты Alembic.
- `insert/` — тестовые JSON-файлы и скрипт первичного наполнения.

> **Примечание.** Сейчас `Env.DATABASE_URL_asyncpg` жёстко настроен на PostgreSQL. Для временной работы с SQLite потребуется адаптация (например, отдельный конфиг и создание `create_async_engine("sqlite+aiosqlite:///")`).

## Инфраструктура и конфигурация
- `requirements.txt` — список Python-зависимостей (Aiogram 3, SQLAlchemy 2.0, Alembic и др.).
- `Dockerfile`, `docker-compose.yml` — окружение для запуска бота и связанных сервисов (PostgreSQL, Redis).
- `*.env` (например, `lombard67bot.env`) — шаблоны переменных окружения: токены Telegram, параметры БД, Redis и ID чатов. Переменная `PGSQL` переключает использование PostgreSQL (`true`) и локальной SQLite (`false`).
- `services/pgdbdata/` — примонтированный каталог с данными PostgreSQL и Redis-дампом из docker-compose (в локальном режим используется SQLite и in-memory cache).
- `docs/database_schema.md` — описание всех ORM-таблиц и их колонок.

## Полезные команды
- Создание виртуальной среды: `python -m venv .venv`
- Активация (PowerShell): `.\.venv\Scripts\Activate.ps1`
- Установка зависимостей: `.\.venv\Scripts\python -m pip install -r requirements.txt`
- Запуск бота: `.\.venv\Scripts\python run.py`
- История заявок хранится в таблицах `evaluation_sessions` и `evaluation_messages` (см. `docs/database_schema.md`).
- Установка/активация через батник: `setup_env.bat`

Документ предназначен для быстрого ориентирования в текущем проекте. Детальная логика конкретных сценариев описана непосредственно в файлах модулей.

