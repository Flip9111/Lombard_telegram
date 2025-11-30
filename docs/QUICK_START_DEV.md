# 🚀 Быстрый старт для разработчиков

## ⚡ За 5 минут

### 1. Клонирование и настройка

```bash
# Клонировать репозиторий
git clone <repository-url>
cd Lombard

# Создать виртуальное окружение
python -m venv .venv

# Активировать (Windows)
.\.venv\Scripts\Activate.ps1

# Установить зависимости
pip install -r requirements.txt
```

### 2. Настройка .env

Создайте файл `.env` в корне проекта:

```bash
# Минимальная конфигурация для локальной разработки
BOT_NAME=testbot
TG_MAIN_BOT_TOKEN=ВАШ_ТОКЕН_ОТ_BOTFATHER
PGSQL=false  # Используем SQLite для разработки
TIMEZONE=Europe/Moscow
ADMIN_IDS_L=ВАШ_TELEGRAM_ID

# Остальные параметры (можно оставить пустыми)
DB_HOST=localhost
DB_PORT=5432
DB_USER=postgres
DB_PASS=
DB_NAME=
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=
DEEPSEEK_API_KEY=
PERPLEXITY_API_KEY=
```

### 3. Инициализация БД

```bash
# Создать SQLite базу
python recreate_db.py
```

### 4. Запуск бота

```bash
python run.py
```

**Готово!** Бот запущен и готов к работе 🎉

---

## 🎯 Первые шаги

### Проверка работы бота

1. Откройте Telegram
2. Найдите вашего бота
3. Отправьте `/start`
4. Вы должны увидеть приветственное сообщение с кнопками

### Получение админских прав

Ваш Telegram ID уже указан в `ADMIN_IDS_L`, поэтому у вас автоматически есть все админские команды:

```
/set_role - Назначить роль
/list_users - Список пользователей
/import_templates - Импорт шаблонов
/dispatch_all_user - Рассылка
/start_evaluation - Начать оценку
```

---

## 🏗️ Структура для разработчика

### Где что находится?

```
bot/
├── main.py                 ← Точка входа, регистрация обработчиков
├── settings.py             ← Конфигурация, константы
│
├── admin_panel/            ← Админ команды
│   ├── handlers.py         ← /set_role, /list_users и т.д.
│   ├── bonus/              ← Управление бонусами
│   └── statistics/         ← Сбор статистики
│
├── database/               ← Всё про БД
│   ├── database.py         ← ORM модели и engine
│   ├── crud/               ← CRUD операции (user, dialogue, etc)
│   └── migration/          ← Alembic миграции
│
├── estimation/             ← Оценка товаров (клиенты)
│   └── handlers.py
│
├── evaluation_chat/        ← Чат оператор-оценщик
│   └── handlers.py
│
├── forward/                ← Пересылка сообщений
│   └── handlers.py
│
└── templates/evaluations/  ← JSON шаблоны оценок
```

### Основные файлы конфигурации

- `.env` — переменные окружения
- `requirements.txt` — Python зависимости
- `bot/settings.py` — настройки бота
- `alembic.ini` — настройки миграций

---

## 🔨 Частые задачи разработчика

### Добавить новую команду

1. Создайте обработчик в нужном модуле:

```python
# bot/my_feature/handlers.py
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router()

@router.message(Command("mycommand"))
async def my_command_handler(message: Message):
    await message.answer("Команда работает!")
```

2. Зарегистрируйте в `bot/main.py`:

```python
from bot.my_feature.handlers import router as my_feature_router

async def start_bot():
    # ...
    dp.include_router(my_feature_router)
    # ...
```

### Работа с базой данных

```python
from bot.database.database import SessionLocal
from bot.database.crud.user_crud import UserCRUD

# ПРАВИЛЬНЫЙ паттерн:
async def my_function(tg_id: int):
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
        
        # Извлекаем данные в переменные ДО закрытия сессии
        user_role = user.role
        user_name = user.first_name
    
    # Используем переменные ПОСЛЕ закрытия сессии
    print(f"{user_name} has role {user_role}")
```

### Создание миграции (для PostgreSQL)

```bash
# После изменения моделей в database.py
alembic revision --autogenerate -m "Описание изменений"

# Применить миграцию
alembic upgrade head
```

### Запуск тестов

```bash
# Все тесты
pytest tests/ -v

# Конкретный файл
pytest tests/test_admin_commands.py -v

# С выводом print()
pytest tests/ -v -s
```

---

## ⚠️ ТОП-3 ошибки новичков

### 1. DetachedInstanceError

```python
# ❌ ОШИБКА
async with SessionLocal() as session:
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)

print(user.role)  # ← DetachedInstanceError!

# ✅ ПРАВИЛЬНО
async with SessionLocal() as session:
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
    user_role = user.role  # Извлекли ДО закрытия

print(user_role)  # ← OK!
```

### 2. MissingGreenlet

```python
# ❌ ОШИБКА
async with SessionLocal() as session:
    users = await UserCRUD.get_all(session)
    for user in users:
        await bot.send_message(user.t_id, "Hi")  # ← MissingGreenlet!

# ✅ ПРАВИЛЬНО
async with SessionLocal() as session:
    users = await UserCRUD.get_all(session)
    user_ids = [u.t_id for u in users]

for user_id in user_ids:
    await bot.send_message(user_id, "Hi")  # ← OK!
```

### 3. Неправильный порядок обработчиков

```python
# ❌ ОШИБКА - forward перехватит всё
register_forward(dp)        # Общий обработчик
register_evaluation_chat(dp)  # Никогда не выполнится!

# ✅ ПРАВИЛЬНО
register_evaluation_chat(dp)  # Специфичный
register_forward(dp)          # Общий (последний)
```

---

## 🐛 Отладка

### Включить подробное логирование

В `run.py` уже настроено логирование через Loguru. Логи пишутся в консоль.

Добавьте свои логи:

```python
from loguru import logger

logger.info("Информация")
logger.debug("Отладка")
logger.warning("Предупреждение")
logger.error("Ошибка")
```

### Проверить состояние БД

```bash
python check_db_quick.py
```

### Посмотреть переменные окружения

```python
from bot.settings import Env

print(f"Bot name: {Env.BOT_NAME}")
print(f"Use Postgres: {Env.USE_POSTGRES}")
print(f"Admin IDs: {Env.ADMIN_IDS}")
```

---

## 📚 Полезные команды

```bash
# Создать venv и установить зависимости
setup_env.bat

# Запустить бота
run_bot.bat
python run.py

# Запустить тесты
run_tests.bat
pytest tests/ -v

# Проверить БД
run_check_db.bat
python check_db_quick.py

# Пересоздать БД (SQLite)
python recreate_db.py

# Применить миграции (PostgreSQL)
alembic upgrade head

# Создать миграцию
alembic revision --autogenerate -m "Description"
```

---

## 📖 Дальнейшее изучение

После быстрого старта изучите:

1. **`PROJECT_DESCRIPTION.md`** — полное описание проекта
2. **`DEVELOPMENT_RULES.md`** — правила разработки
3. **`docs/overview.md`** — обзор архитектуры
4. **`docs/database_schema.md`** — схема БД
5. **`CHANGELOG.md`** — история изменений

---

## 🤝 Workflow разработки

```bash
# 1. Создать ветку для новой фичи
git checkout -b feature/my-feature

# 2. Внести изменения
# ... код ...

# 3. Запустить тесты
pytest tests/ -v

# 4. Проверить линтером (опционально)
flake8 bot/

# 5. Закоммитить
git add .
git commit -m "feat: добавлена новая функция"

# 6. Запушить
git push origin feature/my-feature

# 7. Создать Pull Request
```

---

## 💡 Советы

- **Используйте SQLite** для локальной разработки (`PGSQL=false`)
- **Тестируйте на тестовом боте** перед деплоем на prod
- **Читайте логи** — они очень подробные
- **Не коммитьте .env** — там секретные токены
- **Изучите DEVELOPMENT_RULES.md** — там критически важные правила

---

## ❓ Частые вопросы

**Q: Как получить Telegram ID?**  
A: Напишите боту [@userinfobot](https://t.me/userinfobot)

**Q: Как создать тестового бота?**  
A: Напишите [@BotFather](https://t.me/BotFather) → /newbot

**Q: Где взять супергруппы для тестов?**  
A: Создайте группу → сделайте супергруппой → включите темы (топики) → добавьте бота

**Q: Бот не отвечает на команды**  
A: Проверьте, что бот запущен и токен правильный в .env

**Q: DetachedInstanceError при работе с БД**  
A: Читайте раздел "ТОП-3 ошибки новичков" выше

---

**Удачи в разработке!** 🚀

Если возникнут вопросы — изучите документацию в папке `docs/` или спросите в команде.

