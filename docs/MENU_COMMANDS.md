# Меню команд бота

## Что добавлено

Теперь в Telegram боте появится **кнопка меню** (☰) слева от строки ввода, которая показывает список доступных команд **в зависимости от роли пользователя**.

## 📋 Команды по ролям

### Обычные пользователи (role: `user`)

- `/start` - 🚀 Старт
- `/cancel` - ⏹️ Отмена
- `/help` - ❓ Помощь

### Операторы (role: `operator`)

Базовые команды + дополнительные:

- `/start` - 🚀 Старт
- `/cancel` - ⏹️ Отмена
- `/help` - ❓ Помощь
- `/start_evaluation` - 📝 Начать новую оценку
- `/finish_evaluation` - ✅ Завершить оценку

### Оценщики (role: `evaluator`)

Базовые команды + дополнительные:

- `/start` - 🚀 Старт
- `/cancel` - ⏹️ Отмена
- `/help` - ❓ Помощь
- `/finish_evaluation` - ✅ Завершить оценку

### Администраторы (role: `admin`)

Полный набор команд:

- `/start` - 🚀 Старт
- `/cancel` - ⏹️ Отмена
- `/help` - ❓ Помощь
- `/start_evaluation` - 📝 Начать новую оценку
- `/finish_evaluation` - ✅ Завершить оценку
- `/set_role` - 👤 Установить роль пользователю
- `/set_name` - ✏️ Установить имя пользователю
- `/list_users` - 📋 Список пользователей
- `/dispatch_all_user` - 📢 Рассылка всем

## Как это работает

1. **При запуске бота**: Автоматически устанавливаются команды для всех пользователей из БД в зависимости от их роли
2. **При изменении роли**: Когда администратор меняет роль пользователя через `/set_role`, команды меню автоматически обновляются
3. **Для новых пользователей**: Устанавливаются базовые команды, пока не назначена роль

## Как добавить новые команды

Отредактируйте файл `bot/main.py`, функцию `set_bot_commands`:

```python
async def set_bot_commands(bot: Bot):
    # Команды для всех пользователей
    user_commands = [
        BotCommand(command="start", description="🚀 Запустить бота"),
        BotCommand(command="cancel", description="⏹️ Отменить текущее действие"),
        BotCommand(command="help", description="❓ Помощь"),  # Новая команда
    ]
    
    # Команды для администраторов
    admin_commands = user_commands + [
        BotCommand(command="set_role", description="👤 Установить роль пользователю"),
        # ... остальные команды
    ]
```

## Команды по ролям (опционально)

Если нужно добавить команды для конкретных ролей (операторы, оценщики), можно расширить функцию:

```python
async def set_bot_commands(bot: Bot):
    # Базовые команды
    user_commands = [...]
    
    # Команды для операторов
    operator_commands = user_commands + [
        BotCommand(command="start_evaluation", description="📝 Начать оценку"),
    ]
    
    # Команды для оценщиков
    evaluator_commands = user_commands + [
        BotCommand(command="my_evaluations", description="📊 Мои оценки"),
    ]
    
    # Устанавливаем команды для пользователей по ролям
    async with SessionLocal() as session:
        operators = await UserCRUD.get_users_by_role(session, "operator")
        for operator in operators:
            if operator.t_id:
                await bot.set_my_commands(
                    operator_commands, 
                    scope=BotCommandScopeChat(chat_id=operator.t_id)
                )
```

## Как увидеть изменения

1. Перезапустите бота: `run_bot.bat`
2. Откройте чат с ботом в Telegram
3. Нажмите на кнопку **☰** (меню) слева от строки ввода
4. Увидите список команд

**Примечание:** Если команды не появились сразу:
- Отправьте боту `/start`
- Или закройте и откройте чат заново
- Telegram кэширует команды, может потребоваться несколько секунд

## Технические детали

- **BotCommandScopeDefault()** - команды для всех пользователей
- **BotCommandScopeChat(chat_id=...)** - команды для конкретного пользователя
- Команды устанавливаются при старте бота в функции `in_start()`
- Логируется успешная установка команд: `"Команды бота установлены"`

---

**Обновлено:** 2 ноября 2025

