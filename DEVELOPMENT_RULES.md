# Правила разработки для предотвращения ошибок

## 🔴 Критические правила работы с SQLAlchemy

### 1. **НИКОГДА не используйте ORM объекты после закрытия сессии**

❌ **НЕПРАВИЛЬНО:**
```python
async with SessionLocal() as session:
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
    request = await EvaluationSessionCRUD.create_request(session, user.u_id)

# Сессия закрыта, но мы пытаемся использовать ORM объекты
await message.answer(f"Role: {user.role}")  # DetachedInstanceError!
await send_notification(request.id)  # DetachedInstanceError!
```

✅ **ПРАВИЛЬНО:**
```python
async with SessionLocal() as session:
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
    request = await EvaluationSessionCRUD.create_request(session, user.u_id)
    
    # Извлекаем примитивные значения ДО закрытия сессии
    user_role = user.role
    request_id = request.id

# Теперь используем примитивы
await message.answer(f"Role: {user_role}")
await send_notification(request_id)
```

### 2. **НИКОГДА не выполняйте async I/O внутри блока `async with SessionLocal()`**

❌ **НЕПРАВИЛЬНО:**
```python
async with SessionLocal() as session:
    evaluators = await UserCRUD.get_users_by_role(session, "evaluator")
    for evaluator in evaluators:
        # Отправка сообщения ВНУТРИ блока сессии - MissingGreenlet!
        await bot.send_message(evaluator.t_id, "Hello")
```

✅ **ПРАВИЛЬНО:**
```python
async with SessionLocal() as session:
    evaluators = await UserCRUD.get_users_by_role(session, "evaluator")
    # Извлекаем данные в примитивы
    evaluator_ids = [{"t_id": ev.t_id, "name": ev.name} for ev in evaluators]

# Отправка сообщений ПОСЛЕ закрытия сессии
for evaluator in evaluator_ids:
    await bot.send_message(evaluator["t_id"], "Hello")
```

### 3. **Всегда извлекайте данные из ORM в примитивы/словари**

✅ **Правильный паттерн:**
```python
async with SessionLocal() as session:
    user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
    
    # Создаём словарь с нужными данными
    user_data = {
        "role": user.role,
        "u_id": user.u_id,
        "t_id": user.t_id,
        "in_ban": user.in_ban
    }

# Используем словарь вне сессии
if user_data["role"] == "admin":
    await do_something(user_data["t_id"])
```

---

## 🟡 Правила работы с обработчиками aiogram

### 4. **Порядок регистрации обработчиков имеет значение**

В `bot/main.py` обработчики выполняются **в порядке регистрации**. Более специфичные обработчики должны регистрироваться **раньше** общих.

✅ **ПРАВИЛЬНЫЙ порядок:**
```python
# Сначала специфичные обработчики
register_evaluation_chat(dp)  # Обрабатывает сообщения в активной оценке
register_question(dp)         # Обрабатывает вопросы

# Потом общие обработчики
register_forward(dp)          # Обрабатывает все остальные сообщения
```

### 5. **Используйте `raise SkipHandler()` для передачи управления**

Если обработчик не должен обрабатывать сообщение, используйте `raise SkipHandler()`:

```python
async def get_msg_private(msg: Message, state: FSMContext):
    # Проверяем специальные команды
    if msg.text in {CALL_CMD_ESTIMATE, CALL_CMD_RESET_EVALUATIONS}:
        raise SkipHandler()  # Передаём другому обработчику
    
    # Проверяем активную оценку
    if user_in_active_evaluation:
        raise SkipHandler()  # Передаём обработчику оценки
    
    # Обрабатываем сообщение
    await process_message(msg)
```

### 6. **Проверяйте контекст перед обработкой**

```python
async def relay_evaluation_message(message: Message):
    # Сначала проверяем, что это не команда
    if message.text and message.text.startswith("/"):
        raise SkipHandler()
    
    # Проверяем, что пользователь в активной оценке
    user_data, session_data, target_tg_id = await _get_user_and_session(message)
    if session_data is None:
        raise SkipHandler()  # Нет активной оценки
    
    # Теперь обрабатываем
    await relay_message(message, target_tg_id)
```

---

## 🟢 Правила логирования

### 7. **Добавляйте логи для отладки критических операций**

```python
from loguru import logger

async def start_evaluation(message: Message):
    logger.info("Пользователь %s инициирует оценку", message.from_user.id)
    
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, message.from_user.id)
        logger.debug("Найден пользователь: role=%s, u_id=%s", user.role, user.u_id)
        
        request_id = request.id
    
    logger.info("Создан запрос на оценку: request_id=%s", request_id)
    
    for evaluator in evaluators_data:
        try:
            await bot.send_message(evaluator["t_id"], "Новый запрос")
            logger.info("Отправлено уведомление оценщику %s", evaluator["t_id"])
        except Exception as exc:
            logger.warning("Не удалось отправить уведомление оценщику %s: %s", 
                          evaluator["t_id"], exc)
```

---

## 🔵 Правила тестирования

### 8. **Всегда запускайте тесты после изменений**

```bash
# Запуск всех тестов
pytest tests/ -v

# Запуск конкретного теста
pytest tests/test_evaluation_notifications.py -v

# Запуск с подробным выводом
pytest tests/ -v -s
```

### 9. **Тестируйте на тестовом боте перед боевым**

```bash
# Сначала тестовый бот
run_tests.bat

# Потом боевой
run_bot.bat
```

---

## 📋 Чеклист перед коммитом

- [ ] Все ORM объекты извлечены в примитивы перед выходом из `async with SessionLocal()`
- [ ] Нет async I/O операций внутри блоков сессий БД
- [ ] Обработчики зарегистрированы в правильном порядке (специфичные → общие)
- [ ] Используется `raise SkipHandler()` для передачи управления
- [ ] Добавлены логи для критических операций
- [ ] Тесты проходят успешно (`pytest tests/ -v`)
- [ ] Бот запускается без ошибок импорта

---

## 🚨 Частые ошибки и их решения

### `DetachedInstanceError`
**Причина:** Попытка доступа к атрибутам ORM объекта после закрытия сессии.
**Решение:** Извлеките данные в примитивы ДО выхода из `async with SessionLocal()`.

### `MissingGreenlet`
**Причина:** Async I/O операция (например, `bot.send_message`) внутри блока сессии БД.
**Решение:** Выполняйте все I/O операции ПОСЛЕ закрытия сессии, используя примитивные данные.

### `ImportError: cannot import name 'X' from 'Y'`
**Причина:** Несоответствие имён функций в импортах.
**Решение:** Проверьте, что имя функции в файле совпадает с именем в импорте.

### Сообщения не доходят до пользователя
**Причина:** Другой обработчик перехватывает сообщения раньше.
**Решение:** Проверьте порядок регистрации обработчиков и добавьте проверки с `raise SkipHandler()`.

---

## 📚 Полезные ссылки

- [SQLAlchemy Async Sessions](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
- [aiogram Dispatcher](https://docs.aiogram.dev/en/latest/dispatcher/index.html)
- [Python asyncio](https://docs.python.org/3/library/asyncio.html)
- [loguru Documentation](https://loguru.readthedocs.io/)

---

**Последнее обновление:** 2 ноября 2025

