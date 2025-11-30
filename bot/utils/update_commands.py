"""
Утилита для обновления команд бота при изменении роли пользователя
"""
from aiogram import Bot
from aiogram.types import BotCommand, BotCommandScopeChat
from loguru import logger


async def update_user_commands(bot: Bot, user_tg_id: int, role: str):
    """
    Обновляет команды меню для конкретного пользователя в зависимости от его роли
    
    Args:
        bot: Экземпляр бота
        user_tg_id: Telegram ID пользователя
        role: Роль пользователя ('user', 'operator', 'evaluator', 'admin')
    """
    # Базовые команды для всех
    base_commands = [
        BotCommand(command="start", description="🚀 Старт"),
        BotCommand(command="cancel", description="⏹️ Отмена"),
        BotCommand(command="help", description="❓ Помощь"),
    ]
    
    # Определяем команды в зависимости от роли
    if role == "operator":
        commands = base_commands + [
            BotCommand(command="start_evaluation", description="📝 Начать новую оценку"),
            BotCommand(command="finish_evaluation", description="✅ Завершить оценку"),
        ]
    elif role == "evaluator":
        commands = base_commands + [
            BotCommand(command="finish_evaluation", description="✅ Завершить оценку"),
        ]
    elif role == "admin":
        commands = base_commands + [
            BotCommand(command="start_evaluation", description="📝 Начать новую оценку"),
            BotCommand(command="finish_evaluation", description="✅ Завершить оценку"),
            BotCommand(command="set_role", description="👤 Установить роль пользователю"),
            BotCommand(command="set_name", description="✏️ Установить имя пользователю"),
            BotCommand(command="list_users", description="📋 Список пользователей"),
            BotCommand(command="dispatch_all_user", description="📢 Рассылка всем"),
        ]
    else:  # role == "user" или любая другая
        commands = base_commands.copy()
    
    try:
        await bot.set_my_commands(commands, scope=BotCommandScopeChat(chat_id=user_tg_id))
        logger.info(f"Обновлены команды для пользователя {user_tg_id} с ролью '{role}'")
    except Exception as e:
        logger.warning(f"Не удалось обновить команды для пользователя {user_tg_id}: {e}")

