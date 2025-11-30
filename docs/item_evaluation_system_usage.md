# Руководство по использованию новой системы оценок на основе JSON шаблонов

## Обзор

Новая система оценок использует JSON шаблоны из архива `telegram_export_YYYYMMDD_HHMMSS.zip` и хранит готовые оценки в БД.

### Архитектура

1. **Шаблоны (ItemTemplate)**: хранятся в файлах `categories/**/*.item.json`, кешируются в БД
2. **Готовые оценки (ItemEvaluation)**: хранятся в БД с полным снимком результата
3. **Статистика (TemplateStats)**: автоматически обновляется после каждой оценки

## Использование

### 1. Импорт шаблонов из ZIP архива

```python
from pathlib import Path
from bot.database.database import SessionLocal
from bot.database.item_template_loader import ItemTemplateLoader

async def import_templates():
    async with SessionLocal() as db:
        zip_path = Path("telegram_export_20251119_093947.zip")
        imported, updated, errors = await ItemTemplateLoader.import_from_zip(
            db,
            zip_path
        )
        print(f"Импортировано: {imported}, Обновлено: {updated}, Ошибок: {len(errors)}")
```

### 2. Импорт шаблонов из директории

```python
async def import_from_dir():
    async with SessionLocal() as db:
        categories_dir = Path("archive/categories")
        imported, updated, errors = await ItemTemplateLoader.import_from_directory(
            db,
            categories_dir
        )
```

### 3. Поиск шаблона по категории и названию

```python
async def find_template():
    async with SessionLocal() as db:
        # Ищет конкретный товар, если не найден - ищет типовой шаблон
        template = await ItemTemplateLoader.find_by_title(
            db,
            category_path="Техника/Телефоны/iPhone",
            title="iPhone 12"
        )
        
        if template:
            # Полный JSON шаблон в template.template_data
            template_data = template.template_data
            print(f"Найден шаблон: {template.title}")
```

### 4. Создание оценки

```python
from bot.database.crud.item_evaluation_crud import (
    DeviceCRUD,
    ItemEvaluationCRUD
)

async def create_evaluation():
    async with SessionLocal() as db:
        # 1. Найти или создать устройство
        device = await DeviceCRUD.find_by_serial_or_imei(db, "IMEI123456")
        if not device:
            # Найти шаблон
            template = await ItemTemplateLoader.find_by_title(
                db,
                category_path="Техника/Телефоны/iPhone",
                title="iPhone 12"
            )
            
            device = await DeviceCRUD.create(
                db,
                template_id=template.id,
                template_object_id=template.object_id,
                category_path=template.category_path,
                title="iPhone 12 128GB",
                serial_or_imei="IMEI123456"
            )
        
        # 2. Создать оценку
        # defect_tabs должен содержать выбранные варианты (selected_option_id)
        defect_tabs = [
            {
                "tab_id": "...",
                "tab_name": "Первичная оценка",
                "items": [
                    {
                        "item_id": "...",
                        "title": "Экран",
                        "selected_option_id": "option_uuid_1",  # Выбранный вариант
                        "photo_path": None,  # Путь к фото (если требуется)
                        "options": [...]
                    }
                ]
            }
        ]
        
        evaluation = await ItemEvaluationCRUD.create(
            db,
            device_id=device.id,
            template_id=device.template_id,
            template_object_id=device.template_object_id,
            evaluator_id=user_id,  # ID пользователя из БД
            base_price_rub=10000.0,
            defect_tabs=defect_tabs,
            notes="Примечания к оценке"
        )
        
        print(f"Итоговая цена: {evaluation.final_price_rub} руб")
```

### 5. Расчет цены

```python
from bot.database.item_price_calculator import ItemPriceCalculator

def calculate_price_example():
    base_price = 10000.0
    defect_tabs = [
        {
            "tab_id": "tab1",
            "items": [
                {
                    "item_id": "item1",
                    "selected_option_id": "opt1",
                    "options": [
                        {
                            "option_id": "opt1",
                            "label": "Легкие царапины",
                            "effect": {"type": "PERCENT", "value": 5.0}
                        }
                    ]
                },
                {
                    "item_id": "item2",
                    "selected_option_id": "opt2",
                    "options": [
                        {
                            "option_id": "opt2",
                            "label": "Царапины",
                            "effect": {"type": "FIXED", "value": 500.0}
                        }
                    ]
                }
            ]
        }
    ]
    
    final_price, total_percent, total_fixed, was_rejected = ItemPriceCalculator.calculate_price(
        base_price,
        defect_tabs
    )
    
    # Результат:
    # final_price = 9000.0 (10000 * 0.95 - 500)
    # total_percent = 5.0
    # total_fixed = 500.0
    # was_rejected = False
```

### 6. Получение статистики

```python
from bot.database.crud.item_evaluation_crud import TemplateStatsCRUD

async def get_statistics():
    async with SessionLocal() as db:
        # Получить статистику по шаблону
        stats = await TemplateStatsCRUD.get(db, template_object_id="uuid-шаблона")
        
        if stats:
            print(f"Средняя цена: {stats.avg_final_price_rub}")
            print(f"Медианная цена: {stats.median_final_price_rub}")
            print(f"Количество оценок: {stats.count_evaluations}")
            print(f"Частые варианты: {stats.common_options_json}")
```

### 7. Получение списка оценок

```python
async def list_evaluations():
    async with SessionLocal() as db:
        # По шаблону
        evaluations = await ItemEvaluationCRUD.list_by_template(
            db,
            template_object_id="uuid-шаблона",
            limit=100
        )
        
        # По оценщику
        evaluations = await ItemEvaluationCRUD.list_by_evaluator(
            db,
            evaluator_id=user_id,
            limit=100
        )
        
        # За период
        from datetime import datetime, timedelta
        start = datetime.now() - timedelta(days=30)
        end = datetime.now()
        
        evaluations = await ItemEvaluationCRUD.list_in_period(
            db,
            start=start,
            end=end,
            template_object_id="uuid-шаблона",
            limit=1000
        )
```

## Интеграция с телеграм-ботом

### Пример обработчика команды импорта

```python
from aiogram import Router
from aiogram.types import Message
from bot.database.database import SessionLocal
from bot.database.item_template_loader import ItemTemplateLoader

router = Router()

@router.message(commands=["import_templates"])
async def cmd_import_templates(message: Message):
    # Проверка прав администратора
    if not await is_admin(message.from_user.id):
        await message.answer("У вас нет прав для этой команды")
        return
    
    # Импорт шаблонов
    async with SessionLocal() as db:
        zip_path = Path("templates/archive.zip")
        if not zip_path.exists():
            await message.answer("Архив не найден")
            return
        
        await message.answer("Импорт шаблонов...")
        imported, updated, errors = await ItemTemplateLoader.import_from_zip(
            db,
            zip_path
        )
        
        await message.answer(
            f"Импорт завершен:\n"
            f"Импортировано: {imported}\n"
            f"Обновлено: {updated}\n"
            f"Ошибок: {len(errors)}"
        )
```

## Структура данных

### ItemTemplate (шаблон)

- `object_id`: UUID из JSON файла
- `category_path`: путь категории (например: "Техника/Телефоны/iPhone")
- `title`: название товара
- `is_typical_template`: флаг типового шаблона
- `template_data`: полный JSON шаблон
- `base_price_rub`: базовая цена (кешированная)

### Device (устройство)

- `template_id`: ссылка на шаблон
- `template_object_id`: UUID шаблона
- `category_path`: путь категории
- `title`: название устройства
- `serial_or_imei`: серийник/IMEI

### ItemEvaluation (оценка)

- `device_id`: ссылка на устройство
- `template_object_id`: UUID шаблона
- `evaluator_id`: ID оценщика
- `base_price_rub`: базовая цена
- `final_price_rub`: итоговая цена
- `total_percent`: сумма процентов
- `total_fixed`: сумма фиксированных скидок
- `raw_result_json`: полный снимок defect_tabs с выбранными вариантами

### TemplateStats (статистика)

- `template_object_id`: UUID шаблона
- `avg_final_price_rub`: средняя итоговая цена
- `median_final_price_rub`: медианная итоговая цена
- `count_evaluations`: количество оценок
- `recommended_base_price_rub`: рекомендованная базовая цена
- `common_options_json`: частые варианты выбора

## Миграция БД

После добавления новых моделей нужно создать миграцию:

```bash
# Создание миграции
alembic revision --autogenerate -m "Add item evaluation system tables"

# Применение миграции
alembic upgrade head
```

Или через Python:

```python
from bot.database.database import init_db

async def migrate():
    await init_db()  # Создаст все таблицы, если их нет
```

## Примечания

1. **Файлы vs БД**: Шаблоны хранятся в файлах и кешируются в БД. Файлы остаются источником истины.

2. **Поиск типовых шаблонов**: Если конкретный товар не найден, система автоматически ищет типовой шаблон в категории и родительских категориях.

3. **Статистика**: Обновляется автоматически после каждой оценки, но можно пересчитать вручную через `TemplateStatsCRUD.update_stats_after_evaluation()`.

4. **Расчет цены**: Используется алгоритм из документации:
   - REJECT → цена = 0
   - Иначе: применяются PERCENT и FIXED эффекты последовательно

5. **Валидация**: Перед созданием оценки проверяется структура `defect_tabs` и наличие выбранных вариантов в options.

