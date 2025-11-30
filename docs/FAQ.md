# ❓ FAQ — Часто задаваемые вопросы

> Ответы на самые частые вопросы разработчиков

---

## 🚀 Начало работы

### Q: Как быстро запустить проект?

**A:** Следуй [QUICK_START_DEV.md](QUICK_START_DEV.md):

```bash
setup_env.bat           # Установка окружения
python recreate_db.py   # Создание БД
run_bot.bat            # Запуск
```

⏱️ **5 минут!**

---

### Q: Какие минимальные требования?

**A:**
- Python 3.11+
- Windows/Linux/Mac
- 512 MB RAM (для локальной разработки)
- 1 GB свободного места

Для production:
- PostgreSQL 15+
- Redis 7+
- 2 GB RAM
- 10 GB свободного места

---

### Q: Как получить токен бота?

**A:**
1. Напиши [@BotFather](https://t.me/BotFather) в Telegram
2. Отправь `/newbot`
3. Следуй инструкциям
4. Получишь токен вида `1234567890:AAAAA...`
5. Вставь в `.env` файл

---

### Q: Как узнать свой Telegram ID?

**A:**
- Напиши боту [@userinfobot](https://t.me/userinfobot)
- Он покажет твой ID
- Вставь его в `ADMIN_IDS_L` в `.env`

---

### Q: SQLite или PostgreSQL для разработки?

**A:** **SQLite!**

```bash
# В .env
PGSQL=false
```

PostgreSQL нужен только для production. Для локальной разработки SQLite проще и быстрее.

---

## 🗄️ База данных

### Q: DetachedInstanceError — что это?

**A:** Ты пытаешься обратиться к атрибутам ORM объекта после закрытия сессии БД.

**Решение:**

```python
# ❌ Плохо
async with SessionLocal() as session:
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
print(user.role)  # ← Ошибка!

# ✅ Хорошо
async with SessionLocal() as session:
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
    user_role = user.role  # ← Извлекли ДО закрытия
print(user_role)  # ← OK!
```

**Подробнее:** [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md)

---

### Q: MissingGreenlet — что это?

**A:** Ты выполняешь async I/O операцию (например, `bot.send_message`) внутри блока сессии БД.

**Решение:**

```python
# ❌ Плохо
async with SessionLocal() as session:
    users = await UserCRUD.get_all(session)
    for user in users:
        await bot.send_message(user.t_id, "Hi")  # ← Ошибка!

# ✅ Хорошо
async with SessionLocal() as session:
    users = await UserCRUD.get_all(session)
    user_ids = [u.t_id for u in users]

for user_id in user_ids:
    await bot.send_message(user_id, "Hi")  # ← OK!
```

**Подробнее:** [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md)

---

### Q: Как создать миграцию БД?

**A:**

```bash
# 1. Измени модели в bot/database/database.py
# 2. Создай миграцию
alembic revision --autogenerate -m "Описание изменений"

# 3. Проверь созданный файл в bot/database/migration/versions/

# 4. Примени миграцию
alembic upgrade head
```

**Подробнее:** [docs/migration_guide.md](docs/migration_guide.md)

---

### Q: Как откатить миграцию?

**A:**

```bash
# Откатить последнюю
alembic downgrade -1

# Откатить к конкретной версии
alembic downgrade <revision_id>

# Откатить все
alembic downgrade base
```

---

### Q: Как посмотреть, какие миграции применены?

**A:**

```bash
alembic history
alembic current
```

---

## 🎯 Разработка

### Q: Как добавить новую команду бота?

**A:**

1. Создай обработчик:

```python
# bot/my_feature/handlers.py
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router()

@router.message(Command("mycommand"))
async def my_handler(message: Message):
    await message.answer("Работает!")
```

2. Зарегистрируй в `bot/main.py`:

```python
from bot.my_feature.handlers import router as my_feature_router

async def start_bot():
    # ...
    dp.include_router(my_feature_router)
    # ...
```

**Подробнее:** [CHEATSHEET.md](CHEATSHEET.md)

---

### Q: Почему мой обработчик не срабатывает?

**A:** Скорее всего, проблема в порядке регистрации. Обработчики выполняются **в порядке регистрации**.

```python
# ❌ Плохо - forward перехватит всё
register_forward(dp)           # Общий
register_my_feature(dp)        # Никогда не выполнится!

# ✅ Хорошо
register_my_feature(dp)        # Специфичный
register_forward(dp)           # Общий (последний!)
```

**Подробнее:** [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md)

---

### Q: Как использовать FSM (конечный автомат)?

**A:**

```python
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

# 1. Определяем состояния
class MyStates(StatesGroup):
    waiting_input = State()

# 2. Устанавливаем состояние
@router.message(Command("start_process"))
async def start(message: Message, state: FSMContext):
    await state.set_state(MyStates.waiting_input)
    await message.answer("Введите данные:")

# 3. Обрабатываем в состоянии
@router.message(MyStates.waiting_input)
async def process(message: Message, state: FSMContext):
    data = message.text
    await state.clear()  # Сбрасываем состояние
    await message.answer(f"Получено: {data}")
```

---

### Q: Как пропустить обработчик, если условие не выполнено?

**A:**

```python
from aiogram.exceptions import SkipHandler

@router.message()
async def my_handler(message: Message):
    if not should_handle(message):
        raise SkipHandler()  # Передаём следующему обработчику
    
    # Обрабатываем
    await message.answer("OK")
```

---

## 🧪 Тестирование

### Q: Как запустить тесты?

**A:**

```bash
# Все тесты
pytest tests/ -v

# Конкретный файл
pytest tests/test_admin_commands.py -v

# С выводом print()
pytest tests/ -v -s

# Windows
run_tests.bat
```

---

### Q: Как написать тест?

**A:**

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
```

**Подробнее:** [CHEATSHEET.md](CHEATSHEET.md)

---

### Q: Тесты не проходят после изменения БД

**A:** Пересоздай тестовую БД:

```bash
python recreate_db.py
pytest tests/ -v
```

---

## 🔐 Безопасность

### Q: Где хранить токены и ключи?

**A:** **Только в `.env` файле!**

```bash
# .env (НЕ коммитить в Git!)
TG_MAIN_BOT_TOKEN=1234567890:AAAA...
DEEPSEEK_API_KEY=sk-...
```

**Никогда:**
- ❌ Не хардкодь в коде
- ❌ Не коммить в Git
- ❌ Не отправляй в чат

---

### Q: Как проверить, что .env не в Git?

**A:**

```bash
git status
# .env не должен быть в списке
```

Если .env там есть:

```bash
git rm --cached .env
git commit -m "Remove .env from Git"
```

---

### Q: Как назначить админские права?

**A:**

1. Узнай свой Telegram ID ([@userinfobot](https://t.me/userinfobot))
2. Добавь в `.env`:

```bash
ADMIN_IDS_L=123456789 987654321
```

3. Перезапусти бота

---

### Q: Как назначить роль другому пользователю?

**A:** В боте (от админа):

```
/set_role 123456789 operator
/set_role 987654321 evaluator
```

Роли:
- `user` — обычный пользователь
- `operator` — оператор
- `evaluator` — оценщик
- `admin` — администратор

---

## 📝 Конфигурация

### Q: Какие обязательные переменные в .env?

**A:**

```bash
BOT_NAME=testbot
TG_MAIN_BOT_TOKEN=your_token
PGSQL=false
ADMIN_IDS_L=your_telegram_id
TIMEZONE=Europe/Moscow
```

Остальное можно оставить пустым для локальной разработки.

---

### Q: Как переключиться на PostgreSQL?

**A:**

```bash
# В .env
PGSQL=true
DB_HOST=localhost
DB_PORT=5432
DB_USER=postgres
DB_PASS=your_password
DB_NAME=lombard_db
```

Затем:

```bash
alembic upgrade head
```

---

### Q: Где указать супергруппы для обращений?

**A:** В `.env`:

```bash
SUPERGROUP_GOLD=-1001234567890
SUPERGROUP_TECH=-1001234567891
SUPERGROUP_QUESTIONS=-1001234567892
```

Как получить ID супергруппы:
1. Добавь бота в супергруппу
2. Сделай её форумом
3. ID будет в логах при первом сообщении

---

## 🐛 Отладка

### Q: Бот не запускается

**A:** Проверь:

1. **Токен правильный?**
   ```bash
   # Проверь .env
   cat .env
   ```

2. **Зависимости установлены?**
   ```bash
   pip install -r requirements.txt
   ```

3. **БД создана?**
   ```bash
   python recreate_db.py
   ```

4. **Смотри логи** — там обычно понятно, в чём проблема

---

### Q: Где смотреть логи?

**A:**

- **Консоль** — основные логи (цветные)
- `bot/database/log.log` — логи БД операций

```python
# Добавить свои логи
from loguru import logger

logger.info("Информация")
logger.debug("Отладка")
logger.error("Ошибка")
```

---

### Q: Бот не отвечает на команды

**A:**

1. **Проверь, что бот запущен** — смотри консоль
2. **Проверь токен** в `.env`
3. **Проверь, что бот не заблокирован** пользователем
4. **Смотри логи** — есть ли ошибки

---

### Q: Как включить подробное логирование?

**A:** В `run.py` уже настроено подробное логирование через Loguru. Просто смотри консоль.

Для еще большей детализации добавь в код:

```python
logger.debug("Подробная отладочная информация: %s", data)
```

---

## 🤖 AI интеграции

### Q: Как работает DeepSeek?

**A:** DeepSeek используется для:
- OCR (распознавание текста с фото)
- Умных ответов на вопросы
- Анализа содержимого изображений

Настройка:

```bash
# В .env
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxx
```

**Подробнее:** [DEEPSEEK_INTEGRATION_GUIDE.txt](DEEPSEEK_INTEGRATION_GUIDE.txt)

---

### Q: Как работает Perplexity?

**A:** Perplexity используется для:
- Веб-поиска актуальных цен
- Поиска технических характеристик
- Получения свежей информации

Настройка:

```bash
# В .env
PERPLEXITY_API_KEY=pplx-xxxxxxxxxx
```

---

### Q: AI не работает / ошибки API

**A:** Проверь:

1. **Ключ правильный?**
   ```bash
   echo $DEEPSEEK_API_KEY
   ```

2. **Баланс на счету?** — проверь в личном кабинете API

3. **Интернет работает?**

4. **Смотри логи** — там должно быть сообщение об ошибке API

---

## 📦 Шаблоны оценки

### Q: Как добавить новый шаблон оценки?

**A:**

1. Создай JSON файл `bot/templates/evaluations/my_item.json`:

```json
{
  "category": "electronics",
  "subcategory": "tablets",
  "name": "Планшеты",
  "fields": [
    {
      "id": "brand",
      "type": "text",
      "label": "Марка",
      "required": true
    }
  ]
}
```

2. Или импортируй через `/import_templates` (ZIP архив)

**Подробнее:** [docs/template_import_guide.md](docs/template_import_guide.md)

---

### Q: Как импортировать несколько шаблонов?

**A:**

1. Создай ZIP архив с JSON файлами
2. В боте: `/import_templates`
3. Отправь ZIP файл
4. Бот распакует и проверит все файлы

---

### Q: Ошибка при импорте шаблона

**A:** Проверь структуру JSON:

```json
{
  "category": "обязательно",
  "subcategory": "обязательно",
  "name": "обязательно",
  "fields": [
    {
      "id": "обязательно",
      "type": "text/choice/number",
      "label": "обязательно",
      "required": true/false
    }
  ]
}
```

**Подробнее:** [docs/troubleshooting_templates.md](docs/troubleshooting_templates.md)

---

## 🔄 Git и версионирование

### Q: Как сделать коммит?

**A:**

```bash
git add .
git commit -m "feat: описание изменений"
git push
```

Типы коммитов:
- `feat:` — новая функция
- `fix:` — исправление бага
- `docs:` — обновление документации
- `refactor:` — рефакторинг
- `test:` — добавление тестов

---

### Q: Что не коммитить?

**A:**

❌ **Не коммитить:**
- `.env` — токены и ключи
- `__pycache__/` — скомпилированный Python
- `*.pyc` — скомпилированные файлы
- `local.sqlite3` — локальная БД
- `log.log` — лог-файлы
- `venv/`, `.venv/` — виртуальное окружение

Всё это уже в `.gitignore`

---

### Q: Как создать Pull Request?

**A:**

1. Создай ветку:
   ```bash
   git checkout -b feature/my-feature
   ```

2. Внеси изменения и закоммить

3. Запусти тесты:
   ```bash
   pytest tests/ -v
   ```

4. Запуши:
   ```bash
   git push origin feature/my-feature
   ```

5. Создай PR на GitHub/GitLab

---

## 📚 Документация

### Q: Где найти документацию по конкретной теме?

**A:** Смотри [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md) — там полный индекс всей документации с поиском по темам.

---

### Q: С чего начать изучение?

**A:**

**День 1:**
1. [QUICK_START_DEV.md](QUICK_START_DEV.md) — запустить локально
2. [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) — понять, что это
3. [PROJECT_TREE.md](PROJECT_TREE.md) — изучить структуру

**День 2:**
1. [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md) — **ОБЯЗАТЕЛЬНО!**
2. [ARCHITECTURE.md](ARCHITECTURE.md) — понять архитектуру
3. [CHEATSHEET.md](CHEATSHEET.md) — держать под рукой

---

### Q: Где искать ответ на вопрос?

**A:**

1. **Этот FAQ** — часто задаваемые вопросы
2. [CHEATSHEET.md](CHEATSHEET.md) — команды и паттерны
3. [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md) — правила и ошибки
4. [docs/troubleshooting_templates.md](docs/troubleshooting_templates.md) — проблемы
5. [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md) — полный индекс

---

## 💬 Поддержка

### Q: Не нашёл ответ в документации

**A:**

1. Проверь [docs/troubleshooting_templates.md](docs/troubleshooting_templates.md)
2. Поищи в [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md)
3. Спроси в чате команды
4. Создай issue в репозитории

---

### Q: Нашёл баг, что делать?

**A:**

1. **Проверь логи** — может, это не баг, а ошибка конфигурации
2. **Запусти тесты** — может, тесты показывают проблему
3. **Создай issue** с описанием:
   - Что делал
   - Что ожидал
   - Что получил
   - Логи ошибки
   - Версия Python, ОС

---

### Q: Хочу улучшить документацию

**A:**

1. Найди файл в [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md)
2. Внеси изменения
3. Создай Pull Request
4. 🎉

---

## 🎓 Дополнительные ресурсы

### Официальная документация

- [Aiogram 3](https://docs.aiogram.dev/)
- [SQLAlchemy 2.0](https://docs.sqlalchemy.org/en/20/)
- [Telegram Bot API](https://core.telegram.org/bots/api)
- [Pydantic](https://docs.pydantic.dev/)
- [Pytest](https://docs.pytest.org/)

### Полезные ссылки

- [Python Async/Await](https://docs.python.org/3/library/asyncio.html)
- [Docker](https://docs.docker.com/)
- [PostgreSQL](https://www.postgresql.org/docs/)
- [Redis](https://redis.io/documentation)

---

## 🆘 Срочная помощь

### Проблема: Бот упал в production!

1. **Перезапусти:**
   ```bash
   docker-compose restart bot
   ```

2. **Смотри логи:**
   ```bash
   docker-compose logs -f bot
   ```

3. **Проверь БД:**
   ```bash
   python check_db_quick.py
   ```

4. **Если не помогает** — откат на предыдущую версию

---

### Проблема: База данных повреждена!

1. **Есть бэкап?** — восстанови из бэкапа
2. **Нет бэкапа?** — попробуй:
   ```bash
   python temp_restore.py
   ```
3. **Не помогло?** — пересоздай БД (потеряешь данные!)

---

### Проблема: Все сломалось!

**Не паникуй!** 

1. Смотри логи
2. Читай ошибку внимательно
3. Гугли ошибку
4. Спроси команду
5. Создай issue

**99% проблем решаются логами!**

---

**Не нашёл ответ?** → [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md)

**Последнее обновление:** Ноябрь 2024

