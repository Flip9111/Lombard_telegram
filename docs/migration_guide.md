# Руководство по применению миграции для новой системы оценок

## Миграция БД для новых таблиц

Создана миграция `a1b2c3d4e5f6_add_item_evaluation_tables.py` для добавления новых таблиц:

- `item_templates` - шаблоны товаров из JSON файлов
- `devices` - конкретные устройства
- `item_evaluations` - готовые оценки устройств
- `template_stats` - статистика по шаблонам

## Применение миграции

### Вариант 1: Через Alembic (рекомендуется)

```bash
# Применить миграцию
alembic upgrade head

# Или конкретную ревизию
alembic upgrade a1b2c3d4e5f6

# Откатить миграцию (если нужно)
alembic downgrade -1
```

### Вариант 2: Через Python (если БД можно очистить)

Если текущую БД можно очистить, можно использовать функцию `init_db()`:

```python
from bot.database.database import init_db
import asyncio

async def recreate_db():
    async with engine.begin() as conn:
        # ВНИМАНИЕ: Это удалит ВСЕ данные!
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

asyncio.run(recreate_db())
```

Или проще:

```python
# В bot/database/database.py раскомментировать строку:
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)  # Раскомментировать
        await conn.run_sync(Base.metadata.create_all)

# И запустить:
python -m bot.database.database
```

### Вариант 3: Ручное применение SQL

Если нужно применить миграцию вручную, смотрите содержимое файла:
`bot/database/migration/versions/a1b2c3d4e5f6_add_item_evaluation_tables.py`

## Проверка миграции

После применения миграции можно проверить наличие таблиц:

```python
from bot.database.database import SessionLocal
from sqlalchemy import inspect

async def check_tables():
    async with SessionLocal() as db:
        inspector = inspect(db.bind)
        tables = inspector.get_table_names()
        
        required_tables = [
            'item_templates',
            'devices',
            'item_evaluations',
            'template_stats'
        ]
        
        for table in required_tables:
            if table in tables:
                print(f"✅ Таблица {table} создана")
            else:
                print(f"❌ Таблица {table} не найдена")

asyncio.run(check_tables())
```

## Структура новых таблиц

### item_templates
- `id` (PK)
- `object_id` (UUID, unique)
- `schema_version`
- `category_path`
- `title`
- `is_typical_template`
- `template_data` (JSON)
- `base_price_rub`
- `model`
- `brand`
- `file_path`
- `imported_at`
- `updated_at`

### devices
- `id` (PK)
- `template_id` (FK -> item_templates)
- `template_object_id` (UUID, indexed)
- `category_path`
- `title`
- `serial_or_imei`
- `device_data` (JSON)
- `created_at`

### item_evaluations
- `id` (PK)
- `device_id` (FK -> devices)
- `template_id` (FK -> item_templates)
- `template_object_id` (UUID, indexed)
- `evaluator_id` (FK -> users)
- `base_price_rub`
- `final_price_rub`
- `total_percent`
- `total_fixed`
- `raw_result_json` (JSON)
- `notes`
- `created_at`
- `updated_at`

### template_stats
- `id` (PK)
- `template_object_id` (UUID, unique, indexed)
- `avg_final_price_rub`
- `median_final_price_rub`
- `count_evaluations`
- `recommended_base_price_rub`
- `common_options_json` (JSON)
- `updated_at`

## Примечания

1. Миграция совместима с PostgreSQL и SQLite
2. Все JSON поля поддерживаются в обеих БД
3. Индексы созданы для оптимизации поиска по `template_object_id` и `category_path`
4. Внешние ключи настроены с правильными `ondelete` правилами

