# 🏦 Lombard Telegram Bot

> Многофункциональный Telegram-бот для автоматизации работы сети ломбардов

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![Aiogram](https://img.shields.io/badge/Aiogram-3.13.0-blue.svg)](https://docs.aiogram.dev/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-red.svg)](https://www.sqlalchemy.org/)
[![License](https://img.shields.io/badge/License-Private-yellow.svg)]()

## 📋 Содержание

- [О проекте](#о-проекте)
- [Основные возможности](#основные-возможности)
- [Быстрый старт](#быстрый-старт)
- [Документация](#документация)
- [Технологии](#технологии)
- [Команды бота](#команды-бота)

> 📄 **Нужно быстро?** Смотри [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) — резюме на 1 страницу!

---

## 🎯 О проекте

**Lombard Bot** — это комплексное решение для ломбардов, которое автоматизирует:

- 🔍 Оценку товаров (золото, техника)
- 💬 Коммуникацию с клиентами
- 👥 Внутреннее взаимодействие операторов и оценщиков
- 🎁 Бонусную программу
- 📊 Сбор статистики и аналитики
- 🤖 Умные ответы через AI

**Версия:** 3.0.1  
**Статус:** Production Ready ✅

---

## ✨ Основные возможности

### Для клиентов
- 📸 **Оценка товаров** — отправь фото и получи предварительную оценку
- ❓ **Быстрые ответы** — ответы на частые вопросы
- 📍 **Поиск офисов** — интерактивная карта с ближайшими офисами
- 🎁 **Бонусы** — персональные скидки и акции
- 📜 **История** — просмотр всех своих обращений

### Для операторов
- 📝 **Профессиональная оценка** — система взаимодействия с оценщиками
- 💬 **Диалоги** — прямая связь с клиентами через форумы
- ⚡ **Быстрые ответы** — шаблоны для ускорения работы
- 📊 **Статистика** — отчёты по работе

### Для администраторов
- 👥 **Управление пользователями** — назначение ролей, баны
- 📢 **Массовые рассылки** — уведомления всем клиентам
- 📦 **Импорт шаблонов** — управление формами оценки
- 📈 **Аналитика** — детальная статистика работы бота

### AI интеграции
- 🤖 **DeepSeek** — распознавание текста с фото, умные ответы
- 🔍 **Perplexity** — актуальные цены и информация из интернета

---

## 🚀 Быстрый старт

### 1. Установка

```bash
# Клонирование репозитория
git clone <repository-url>
cd Lombard

# Автоматическая настройка (Windows)
setup_env.bat

# Или вручную
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Конфигурация

Создайте файл `.env` в корне проекта:

```bash
# Основные параметры
BOT_NAME=ruslombardbot
TG_MAIN_BOT_TOKEN=1234567890:XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX

# База данных (для разработки используйте SQLite)
PGSQL=false
DB_HOST=localhost
DB_PORT=5432
DB_USER=postgres
DB_PASS=your_password
DB_NAME=lombard_db

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=

# Супергруппы (форумы для обращений)
SUPERGROUP_GOLD=-1001234567890
SUPERGROUP_TECH=-1001234567891
SUPERGROUP_QUESTIONS=-1001234567892

# Администраторы (Telegram ID через пробел)
ADMIN_IDS_L=123456789 987654321

# Timezone
TIMEZONE=Europe/Moscow

# AI (опционально)
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxx
PERPLEXITY_API_KEY=pplx-xxxxxxxxxx
```

### 3. Инициализация базы данных

```bash
# Для SQLite (локальная разработка)
python recreate_db.py

# Для PostgreSQL (production)
alembic upgrade head
```

### 4. Запуск

```bash
# Windows
run_bot.bat

# Linux/Mac
python run.py
```

🎉 **Готово!** Бот запущен и готов к работе.

### 5. Быстрое тестирование (опционально)

Для тестирования интерфейса оценщика без создания оценки вручную:

```bash
# В .env добавьте:
SEED_TEST_EVALUATION=1
TEST_EVALUATOR_TG_ID=ваш_telegram_id

# Перезапустите бота
python run.py
```

Вам автоматически придёт тестовая оценка! 🧪

> 📖 Подробнее: [QUICK_START_TESTING.md](QUICK_START_TESTING.md) (2 минуты)

---

## 📚 Документация

> 📋 **[DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md)** — полный навигатор по всей документации

### Для начинающих
- 📘 **[QUICK_START_DEV.md](QUICK_START_DEV.md)** — быстрый старт для разработчиков (5 минут)
- 🧪 **[QUICK_START_TESTING.md](QUICK_START_TESTING.md)** — тестирование интерфейса за 2 минуты
- 📗 **[PROJECT_DESCRIPTION.md](PROJECT_DESCRIPTION.md)** — полное описание проекта
- 📙 **[ARCHITECTURE.md](ARCHITECTURE.md)** — архитектура и схемы
- 📝 **[CHEATSHEET.md](CHEATSHEET.md)** — шпаргалка по командам
- 🔄 **[USER_FLOWS.md](USER_FLOWS.md)** — пользовательские сценарии
- ❓ **[FAQ.md](FAQ.md)** — часто задаваемые вопросы

### Для разработчиков
- 🔧 **[DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md)** — правила разработки ⚠️ **ВАЖНО!**
- 📊 **[docs/database_schema.md](docs/database_schema.md)** — схема базы данных
- 🔄 **[docs/migration_guide.md](docs/migration_guide.md)** — работа с миграциями

### Руководства
- 📝 **[docs/item_evaluation_system_usage.md](docs/item_evaluation_system_usage.md)** — система оценок
- 📦 **[docs/template_import_guide.md](docs/template_import_guide.md)** — импорт шаблонов
- 🎁 **[docs/price_hints_feature.md](docs/price_hints_feature.md)** — подсказки по ценам
- 🧪 **[docs/test_evaluation_setup.md](docs/test_evaluation_setup.md)** — тестовая оценка (детали)
- ❓ **[docs/troubleshooting_templates.md](docs/troubleshooting_templates.md)** — решение проблем

### Дополнительно
- 📋 **[CHANGELOG.md](CHANGELOG.md)** — история изменений
- 📝 **[MENU_COMMANDS.md](MENU_COMMANDS.md)** — все команды бота
- 🤖 **[DEEPSEEK_INTEGRATION_GUIDE.txt](DEEPSEEK_INTEGRATION_GUIDE.txt)** — интеграция с AI

---

## 🛠️ Технологии

### Backend
- **Python 3.11+** — основной язык
- **Aiogram 3.13.0** — асинхронный фреймворк для Telegram Bot API
- **SQLAlchemy 2.0** — ORM для работы с БД
- **Alembic** — миграции базы данных
- **Pydantic** — валидация данных

### База данных
- **PostgreSQL** — основная БД (production)
- **SQLite** — для локальной разработки
- **Redis** — кэширование и FSM storage

### Дополнительно
- **aiogram-dialog** — интерактивные диалоги
- **Loguru** — продвинутое логирование
- **Docker** — контейнеризация
- **Pytest** — тестирование

### AI интеграции
- **OpenAI API** (DeepSeek) — обработка текста и изображений
- **Perplexity API** — веб-поиск и актуальная информация

---

## 🎮 Команды бота

### Базовые команды
```
/start - Запуск бота и главное меню
/cancel - Отмена текущей операции
/help - Справка по использованию
```

### Для операторов
```
/start_evaluation - Начать новую профессиональную оценку
/finish_evaluation - Завершить активную оценку
```

### Для администраторов
```
/set_role <tg_id> <role> - Назначить роль (user/operator/evaluator/admin)
/set_name <tg_id> <name> - Изменить имя пользователя
/list_users [page] - Список пользователей (по 50 на странице)
/dispatch_all_user - Массовая рассылка
/close_all_dialogues - Закрыть все активные диалоги
/import_templates - Импорт шаблонов оценки из ZIP
/ban <thread_id> - Заблокировать пользователя
/unban <thread_id> - Разблокировать пользователя
```

---

## 🧪 Тестирование

```bash
# Запуск всех тестов
pytest tests/ -v

# Конкретный модуль
pytest tests/test_admin_commands.py -v

# С покрытием кода
pytest --cov=bot tests/

# Через bat-файл (Windows)
run_tests.bat
```

---

## 🐳 Docker

```bash
# Запуск через Docker Compose
docker-compose up -d

# Просмотр логов
docker-compose logs -f bot

# Остановка
docker-compose down
```

---

## 📊 Структура проекта

```
Lombard/
├── bot/                    # Основной код бота
│   ├── admin_panel/        # Админ-панель
│   ├── ai_assistant/       # DeepSeek интеграция
│   ├── database/           # Модели и CRUD
│   ├── estimation/         # Оценка товаров
│   ├── evaluation_chat/    # Чат оператор-оценщик
│   ├── forward/            # Пересылка сообщений
│   ├── map/                # Карта офисов
│   ├── perplexity/         # Perplexity интеграция
│   ├── question/           # Вопросы и поддержка
│   ├── templates/          # JSON шаблоны
│   ├── main.py             # Точка входа
│   └── settings.py         # Конфигурация
├── docs/                   # Документация
├── tests/                  # Тесты
├── scripts/                # Служебные скрипты
├── requirements.txt        # Зависимости
├── docker-compose.yml      # Docker конфигурация
└── run.py                  # Запуск бота
```

---

## 🤝 Разработка

### Перед началом работы

1. **Прочитайте [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md)** ⚠️
   - Критически важные правила работы с SQLAlchemy
   - Частые ошибки и их решения
   - Чеклист перед коммитом

2. **Изучите [QUICK_START_DEV.md](QUICK_START_DEV.md)**
   - Быстрый старт за 5 минут
   - Структура проекта
   - Частые задачи

3. **Настройте локальное окружение**
   ```bash
   # Используйте SQLite для разработки
   PGSQL=false
   
   # Создайте тестового бота в @BotFather
   # Укажите его токен в .env
   ```

### Workflow

```bash
# 1. Создать ветку
git checkout -b feature/my-feature

# 2. Внести изменения
# ... код ...

# 3. Запустить тесты
pytest tests/ -v

# 4. Закоммитить
git commit -m "feat: описание изменений"

# 5. Создать Pull Request
```

### Типы коммитов

```
feat: новая функция
fix: исправление бага
docs: обновление документации
refactor: рефакторинг кода
test: добавление тестов
style: форматирование кода
chore: обновление зависимостей
```

---

## 🔐 Безопасность

- ⚠️ **Никогда не коммитьте `.env` файлы**
- 🔑 Храните токены и ключи в переменных окружения
- 👥 Используйте систему ролей для разграничения доступа
- 🛡️ Регулярно обновляйте зависимости

---

## 📞 Поддержка

При возникновении проблем:

1. Проверьте [docs/troubleshooting_templates.md](docs/troubleshooting_templates.md)
2. Изучите логи: `bot/database/log.log`
3. Запустите проверку БД: `python check_db_quick.py`
4. Обратитесь к команде разработки

---

## 📄 Лицензия

Проект разработан для внутреннего использования сети ломбардов.

---

## 🙏 Благодарности

Спасибо всем контрибьюторам и разработчикам open-source библиотек, которые делают этот проект возможным!

---

**Разработано с ❤️ для автоматизации работы ломбардов**
