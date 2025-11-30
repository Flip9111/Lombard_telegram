# 🎯 Шпаргалка для разработчиков

> Быстрый справочник по наиболее используемым командам и паттернам

---

## ⚡ Быстрые команды

### Запуск и управление

```bash
# Запуск бота
python run.py                # Linux/Mac
run_bot.bat                  # Windows

# Тесты
pytest tests/ -v             # Все тесты
pytest tests/test_admin_commands.py -v  # Один файл
run_tests.bat               # Windows (все тесты)

# База данных
python recreate_db.py        # Пересоздать SQLite БД
python check_db_quick.py     # Проверить состояние БД
run_check_db.bat            # Windows (проверка БД)

# Миграции (PostgreSQL)
alembic upgrade head         # Применить все миграции
alembic revision --autogenerate -m "Описание"  # Создать миграцию
alembic downgrade -1         # Откатить последнюю миграцию
alembic history              # История миграций

# Установка окружения
setup_env.bat               # Автоматическая настройка (Windows)
```

---

## 🔧 Паттерны работы с БД

### ✅ ПРАВИЛЬНО: Извлечение данных в переменные

```python
from bot.database.database import SessionLocal
from bot.database.crud.user_crud import UserCRUD

async def my_handler(message: Message):
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        
        # Извлекаем ВСЕ нужные данные ДО закрытия сессии
        user_role = user.role
        user_name = user.first_name
        user_id = user.u_id
        is_banned = user.in_ban
    
    # Используем переменные ПОСЛЕ закрытия сессии
    if is_banned:
        await message.answer("Вы заблокированы")
    else:
        await message.answer(f"Привет, {user_name}! Роль: {user_role}")
```

### ❌ НЕПРАВИЛЬНО: Использование ORM объектов после сессии

```python
async def bad_handler(message: Message):
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
    
    # ❌ DetachedInstanceError!
    await message.answer(f"Role: {user.role}")
```

### ✅ ПРАВИЛЬНО: Список объектов в словари

```python
async with SessionLocal() as session:
    users = await UserCRUD.get_users_by_role(session, "evaluator")
    
    # Извлекаем в список словарей
    evaluators_data = [
        {
            "t_id": user.t_id,
            "name": user.first_name,
            "role": user.role
        }
        for user in users
    ]

# Используем список после закрытия сессии
for evaluator in evaluators_data:
    await bot.send_message(evaluator["t_id"], "Новая заявка!")
```

### ❌ НЕПРАВИЛЬНО: I/O внутри сессии

```python
async with SessionLocal() as session:
    users = await UserCRUD.get_all(session)
    for user in users:
        # ❌ MissingGreenlet!
        await bot.send_message(user.t_id, "Hi")
```

---

## 🎯 Создание обработчиков

### Базовый обработчик команды

```python
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router()

@router.message(Command("mycommand"))
async def my_command(message: Message):
    await message.answer("Команда выполнена!")
```

### FSM обработчик

```python
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

class MyStates(StatesGroup):
    waiting_for_input = State()

@router.message(Command("start_process"))
async def start_process(message: Message, state: FSMContext):
    await state.set_state(MyStates.waiting_for_input)
    await message.answer("Введите данные:")

@router.message(MyStates.waiting_for_input)
async def process_input(message: Message, state: FSMContext):
    user_input = message.text
    await state.clear()
    await message.answer(f"Получено: {user_input}")
```

### Обработчик с пропуском

```python
from aiogram.exceptions import SkipHandler

@router.message()
async def my_handler(message: Message):
    # Проверяем условие
    if not should_handle(message):
        raise SkipHandler()  # Передаём следующему обработчику
    
    # Обрабатываем
    await message.answer("OK")
```

---

## 🔑 CRUD операции

### Пользователи

```python
from bot.database.crud.user_crud import UserCRUD

async with SessionLocal() as session:
    # Получить по Telegram ID
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
    
    # Создать нового
    user = await UserCRUD.create_user(session, tg_id, first_name, last_name, username)
    
    # Обновить роль
    await UserCRUD.update_user_role(session, tg_id, "admin")
    
    # Получить всех по роли
    operators = await UserCRUD.get_users_by_role(session, "operator")
    
    # Бан/разбан
    await UserCRUD.ban_user(session, tg_id)
    await UserCRUD.unban_user(session, tg_id)
```

### Диалоги

```python
from bot.database.crud.dialogue_crud import DialogueCRUD

async with SessionLocal() as session:
    # Создать диалог
    dialogue = await DialogueCRUD.create_dialogue(
        session, 
        user_id=user.u_id,
        title="Золотое кольцо",
        topic="gold"
    )
    
    # Обновить thread_id
    await DialogueCRUD.update_thread_id(session, dialogue.d_id, thread_id)
    
    # Получить активные диалоги пользователя
    dialogues = await DialogueCRUD.get_user_dialogues(session, user.u_id)
    
    # Закрыть диалог
    await DialogueCRUD.close_dialogue(session, dialogue.d_id)
```

### Оценки (Evaluation Sessions)

```python
from bot.database.crud.evaluation_session_crud import EvaluationSessionCRUD

async with SessionLocal() as session:
    # Создать сессию оценки
    eval_session = await EvaluationSessionCRUD.create_request(
        session, 
        operator_id=operator.u_id
    )
    
    # Принять оценку (оценщиком)
    await EvaluationSessionCRUD.accept_request(
        session, 
        eval_session.id, 
        evaluator_id=evaluator.u_id
    )
    
    # Завершить оценку
    await EvaluationSessionCRUD.close_request(session, eval_session.id)
    
    # Получить активную сессию пользователя
    active = await EvaluationSessionCRUD.get_active_session_for_user(
        session, 
        user_tg_id
    )
```

---

## 📨 Работа с сообщениями

### Отправка сообщений

```python
# Обычное сообщение
await message.answer("Текст")

# С клавиатурой
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

keyboard = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="Кнопка 1"), KeyboardButton(text="Кнопка 2")]],
    resize_keyboard=True
)
await message.answer("Выберите:", reply_markup=keyboard)

# С inline кнопками
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="Принять", callback_data="accept_123")]
    ]
)
await message.answer("Новая заявка", reply_markup=keyboard)

# В супергруппу с топиком
await bot.send_message(
    chat_id=SUPERGROUP_ID,
    text="Сообщение",
    message_thread_id=thread_id
)
```

### Обработка callback query

```python
from aiogram.types import CallbackQuery

@router.callback_query(lambda c: c.data.startswith("accept_"))
async def process_callback(callback: CallbackQuery):
    session_id = int(callback.data.split("_")[1])
    
    # Делаем что-то с session_id
    
    await callback.answer("Принято!")  # Всплывающее уведомление
    await callback.message.edit_text("✅ Оценка принята")
```

---

## 🗂️ Работа с супергруппами

### Создание топика

```python
# Создать топик в супергруппе
topic = await bot.create_forum_topic(
    chat_id=Env.SUPERGROUP_GOLD,
    name=f"Золотое кольцо от {user_name}"
)
thread_id = topic.message_thread_id

# Сохранить thread_id в БД
async with SessionLocal() as session:
    await DialogueCRUD.update_thread_id(session, dialogue_id, thread_id)
```

### Отправка в топик

```python
# Отправить сообщение в конкретный топик
await bot.send_message(
    chat_id=Env.SUPERGROUP_GOLD,
    text="Новое сообщение",
    message_thread_id=thread_id
)

# Отправить фото в топик
await bot.send_photo(
    chat_id=Env.SUPERGROUP_GOLD,
    photo=photo_file_id,
    caption="Описание",
    message_thread_id=thread_id
)
```

---

## 🤖 AI интеграции

### DeepSeek

```python
from openai import OpenAI
from bot.settings import Env

client = OpenAI(
    api_key=Env.DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

# Текстовый запрос
response = client.chat.completions.create(
    model="deepseek-chat",
    messages=[
        {"role": "system", "content": "Ты помощник в ломбарде."},
        {"role": "user", "content": "Сколько стоит iPhone 14?"}
    ]
)
answer = response.choices[0].message.content
```

### Perplexity

```python
from openai import OpenAI
from bot.settings import Env

client = OpenAI(
    api_key=Env.PERPLEXITY_API_KEY,
    base_url="https://api.perplexity.ai"
)

# Веб-поиск
response = client.chat.completions.create(
    model="llama-3.1-sonar-small-128k-online",
    messages=[
        {"role": "user", "content": "Актуальная цена iPhone 15 Pro в России"}
    ]
)
answer = response.choices[0].message.content
```

---

## 📝 Логирование

```python
from loguru import logger

# Уровни логирования
logger.debug("Отладочная информация")
logger.info("Информационное сообщение")
logger.warning("Предупреждение")
logger.error("Ошибка")
logger.critical("Критическая ошибка")

# С переменными
logger.info("Пользователь %s запросил оценку", user_id)
logger.error("Не удалось отправить сообщение: %s", error)

# С исключениями
try:
    risky_operation()
except Exception as e:
    logger.exception("Произошла ошибка:")  # Включает traceback
```

---

## ⚙️ Переменные окружения

```python
from bot.settings import Env

# Основные параметры
bot_name = Env.BOT_NAME
token = Env.TG_MAIN_BOT_TOKEN

# База данных
use_postgres = Env.USE_POSTGRES  # True/False
db_url = Env.DATABASE_URL

# Супергруппы (в settings.py нет, нужно добавить)
# Обычно используются напрямую из .env

# Админы
admin_ids = Env.ADMIN_IDS  # List[int]

# AI ключи
deepseek_key = Env.DEEPSEEK_API_KEY
perplexity_key = Env.PERPLEXITY_API_KEY

# Timezone
from bot.settings import TIMEZONE
# TIMEZONE - это pytz.timezone объект
```

---

## 🔄 Регистрация обработчиков

### В bot/main.py

```python
from bot.my_module.handlers import register_my_module

async def start_bot():
    # ...
    
    # Регистрация в правильном порядке
    # (специфичные ПЕРЕД общими!)
    
    register_evaluation_chat(dp)   # Специфичный
    register_my_module(dp)         # Твой модуль
    register_forward(dp)           # Общий (последний!)
    
    # ...
```

### В модуле

```python
# bot/my_module/handlers.py
from aiogram import Router, Dispatcher

router = Router()

@router.message(Command("mycommand"))
async def my_handler(message: Message):
    await message.answer("Hello!")

def register_my_module(dp: Dispatcher):
    dp.include_router(router)
```

---

## 🧪 Написание тестов

```python
# tests/test_my_feature.py
import pytest
from bot.database.database import SessionLocal
from bot.database.crud.user_crud import UserCRUD

@pytest.mark.asyncio
async def test_create_user():
    async with SessionLocal() as session:
        user = await UserCRUD.create_user(
            session,
            tg_id=123456789,
            first_name="Test",
            last_name="User",
            username="testuser"
        )
        
        assert user.t_id == 123456789
        assert user.first_name == "Test"
        assert user.role == "user"
```

---

## 🚨 Частые ошибки

### 1. DetachedInstanceError

**Ошибка:** Обращение к атрибутам ORM объекта после закрытия сессии

**Решение:**
```python
# ❌ Плохо
async with SessionLocal() as session:
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
print(user.role)  # Ошибка!

# ✅ Хорошо
async with SessionLocal() as session:
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
    user_role = user.role
print(user_role)  # OK!
```

### 2. MissingGreenlet

**Ошибка:** Async I/O операции внутри блока сессии БД

**Решение:**
```python
# ❌ Плохо
async with SessionLocal() as session:
    users = await UserCRUD.get_all(session)
    for user in users:
        await bot.send_message(user.t_id, "Hi")  # Ошибка!

# ✅ Хорошо
async with SessionLocal() as session:
    users = await UserCRUD.get_all(session)
    user_ids = [u.t_id for u in users]

for user_id in user_ids:
    await bot.send_message(user_id, "Hi")  # OK!
```

### 3. Обработчики не срабатывают

**Причина:** Неправильный порядок регистрации

**Решение:** Регистрируй специфичные обработчики ПЕРЕД общими:
```python
# ✅ Правильно
register_evaluation_chat(dp)  # Специфичный
register_forward(dp)          # Общий (последний)

# ❌ Неправильно
register_forward(dp)          # Перехватит всё!
register_evaluation_chat(dp)  # Никогда не выполнится
```

---

## 📋 Чеклист перед коммитом

- [ ] Все ORM объекты извлечены в примитивы перед выходом из `async with SessionLocal()`
- [ ] Нет async I/O операций внутри блоков сессий БД
- [ ] Добавлены логи для важных операций
- [ ] Тесты проходят: `pytest tests/ -v`
- [ ] Бот запускается без ошибок: `python run.py`
- [ ] Код отформатирован (если используется форматтер)
- [ ] Не закоммичен `.env` файл

---

## 🔗 Полезные ссылки

### Документация проекта
- [QUICK_START_DEV.md](QUICK_START_DEV.md) — быстрый старт
- [PROJECT_DESCRIPTION.md](PROJECT_DESCRIPTION.md) — полное описание
- [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md) — правила разработки ⚠️
- [ARCHITECTURE.md](ARCHITECTURE.md) — архитектура

### Внешняя документация
- [Aiogram 3 Docs](https://docs.aiogram.dev/)
- [SQLAlchemy 2.0 Docs](https://docs.sqlalchemy.org/en/20/)
- [Telegram Bot API](https://core.telegram.org/bots/api)
- [Loguru Docs](https://loguru.readthedocs.io/)

---

## ⚡ Горячие клавиши (IDE)

### PyCharm / VS Code
```
Ctrl + /          - Закомментировать/раскомментировать
Ctrl + D          - Дублировать строку
Ctrl + Shift + F  - Поиск по всему проекту
F2                - Переименовать (refactor)
Ctrl + Click      - Перейти к определению
```

---

**Сохрани эту шпаргалку в закладки!** 🔖

*Последнее обновление: Ноябрь 2024*

