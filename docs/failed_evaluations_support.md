# Поддержка неудачных оценок в подсказках

## Описание

С версии v1.0.5 система поддерживает отображение неудачных оценок в подсказках для оценщиков. Теперь оценщик видит не только успешные оценки, но и те, которые были отменены или отклонены.

## Зачем это нужно?

1. **Полная картина**: Оценщик видит все попытки оценки устройства, даже неудачные
2. **Прозрачность**: Видно, что устройство уже пытались оценить, но не получилось
3. **Контекст**: Помогает понять, почему предыдущие оценки были неудачными

## Изменения в базе данных

### Новая миграция

Файл: `bot/database/migration/versions/b2c3d4e5f6a7_add_status_to_item_evaluation.py`

Добавлены два новых поля в таблицу `item_evaluations`:

1. **`status`** (String, обязательное, по умолчанию `'completed'`)
   - `'completed'` - оценка успешно завершена
   - `'cancelled'` - оценка отменена (клиент передумал, ошибка оператора и т.д.)
   - `'rejected'` - оценка отклонена (клиент не согласен с ценой, не выкупил и т.д.)

2. **`cancellation_reason`** (Text, необязательное)
   - Причина отмены или отклонения оценки
   - Заполняется только если `status != 'completed'`

### Применение миграции

```bash
alembic upgrade head
```

## Как сохранять неудачные оценки

### При успешном завершении (по умолчанию)

```python
from bot.database.crud.item_evaluation_crud import ItemEvaluationCRUD

# Создаем успешную оценку (status='completed' по умолчанию)
evaluation = await ItemEvaluationCRUD.create(
    db,
    device_id=device_id,
    template_id=template_id,
    template_object_id=template_object_id,
    evaluator_id=evaluator_id,
    base_price_rub=50000,
    defect_tabs=defect_tabs,
    notes="Оценка завершена успешно"
)
```

### При отмене оценки

```python
# Создаем отмененную оценку
evaluation = await ItemEvaluationCRUD.create(
    db,
    device_id=device_id,
    template_id=template_id,
    template_object_id=template_object_id,
    evaluator_id=evaluator_id,
    base_price_rub=50000,
    defect_tabs=defect_tabs,
    notes="Оценка отменена"
)

# После создания обновляем статус
evaluation.status = 'cancelled'
evaluation.cancellation_reason = "Клиент передумал продавать устройство"
await db.commit()
```

### При отклонении оценки

```python
# Создаем отклоненную оценку
evaluation = await ItemEvaluationCRUD.create(
    db,
    device_id=device_id,
    template_id=template_id,
    template_object_id=template_object_id,
    evaluator_id=evaluator_id,
    base_price_rub=50000,
    defect_tabs=defect_tabs,
    notes="Оценка отклонена"
)

# После создания обновляем статус
evaluation.status = 'rejected'
evaluation.cancellation_reason = "Клиент не согласен с предложенной ценой"
await db.commit()
```

## Как отображаются неудачные оценки

### В подсказках по базовой цене

```
💡 Последние оценки:

📌 iPhone 14 128GB (точное совпадение)
   Цена: 45000 руб.
   Дата: 18.11.2025 14:30

📌 iPhone 14 128GB (точное совпадение) ❌ (оценка неудачная)
   Цена: 47000 руб.
   Дата: 15.11.2025 10:15

📌 iPhone 14 128GB (точное совпадение)
   Цена: 42000 руб.
   Дата: 12.11.2025 16:45
```

### В подсказках по дефектам

```
💡 Предыдущие уменьшения цены за этот дефект:

📋 iPhone 14 128GB
   Уменьшение: 7000 ₽
   Дата: 18.11.2025 14:30

📋 iPhone 14 128GB ❌ (оценка неудачная)
   Уменьшение: 5000 ₽
   Дата: 15.11.2025 10:15

📋 iPhone 13 256GB ⚠️ (другая модель)
   Уменьшение: 6000 ₽
   Дата: 12.11.2025 16:45
```

## Примеры использования

### Сценарий 1: Клиент передумал

```python
# Оператор начал оценку, заполнил карточку, оценщик принял
# Но клиент передумал и ушел

# Сохраняем оценку как отмененную
evaluation.status = 'cancelled'
evaluation.cancellation_reason = "Клиент ушел до завершения оценки"
await db.commit()
```

### Сценарий 2: Клиент не согласен с ценой

```python
# Оценщик провел оценку, клиент не согласен с ценой

evaluation.status = 'rejected'
evaluation.cancellation_reason = "Клиент ожидал более высокую цену"
await db.commit()
```

### Сценарий 3: Техническая ошибка

```python
# Произошла ошибка в процессе оценки

evaluation.status = 'cancelled'
evaluation.cancellation_reason = "Техническая ошибка: не удалось загрузить фото"
await db.commit()
```

## Важные моменты

1. **Все оценки сохраняются**: Даже неудачные оценки сохраняются в БД для статистики
2. **Подсказки включают все**: Система показывает и успешные, и неудачные оценки
3. **Визуальная отметка**: Неудачные оценки помечаются значком ❌
4. **Причина сохраняется**: В поле `cancellation_reason` можно указать детали
5. **Обратная совместимость**: Старые оценки без поля `status` считаются успешными

## Статистика

### Получение статистики по успешности

```python
from sqlalchemy import select, func

# Считаем успешные и неудачные оценки
stmt = (
    select(
        ItemEvaluation.status,
        func.count(ItemEvaluation.id).label('count')
    )
    .where(ItemEvaluation.template_object_id == template_object_id)
    .group_by(ItemEvaluation.status)
)
result = await db.execute(stmt)
stats = {row.status: row.count for row in result}

print(f"Успешных: {stats.get('completed', 0)}")
print(f"Отмененных: {stats.get('cancelled', 0)}")
print(f"Отклоненных: {stats.get('rejected', 0)}")
```

## Будущие улучшения

1. Добавить фильтр для отображения только успешных оценок в подсказках
2. Добавить аналитику по причинам отмены оценок
3. Добавить уведомление менеджеру при частых отменах
4. Добавить автоматическое определение причин отмены

