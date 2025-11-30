from aiogram import Dispatcher
from aiogram.client.bot import DefaultBotProperties, Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeDefault, BotCommandScopeChat
from aiogram_dialog import setup_dialogs
from loguru import logger

from bot.admin_panel import register_admin_panel
from bot.admin_panel.ban import register_admin_panel_ban
from bot.admin_panel.bonus import register_bonus
from bot.admin_panel.last_restart import register_last_restart
from bot.admin_panel.send_mail import register_admin_panel_send_mail
from bot.admin_panel.shortcuts import register_admin_panel_shortcuts
from bot.admin_panel.statistics import register_admin_statistics
from bot.ai_assistant import register_ai_assistant
from bot.perplexity import register_perplexity
from bot.database.crud.user_crud import UserCRUD
from bot.database.database import init_db, SessionLocal, User
from bot.estimation import register_estimation
from bot.evaluation_chat import register_evaluation_chat
from bot.filters.reply_action import ReplyAction
from bot.forward import register_forward
from bot.init import register_init
from bot.map import register_map
from bot.question import register_question
from bot.settings import Env
from bot.template_import import register_handlers as register_template_import
from bot.utils.seeding import seed_test_evaluation


async def set_bot_commands(bot: Bot):
    """Устанавливает команды бота для меню в зависимости от роли"""
    
    # Базовые команды для всех
    base_commands = [
        BotCommand(command="start", description="🚀 Старт"),
        BotCommand(command="cancel", description="⏹️ Отмена"),
        BotCommand(command="help", description="❓ Помощь"),
    ]
    
    # Команды для обычных пользователей (без роли или role='user')
    user_commands = base_commands.copy()
    
    # Команды для операторов
    operator_commands = base_commands + [
        BotCommand(command="start_evaluation", description="📝 Начать новую оценку"),
        BotCommand(command="finish_evaluation", description="✅ Завершить оценку"),
    ]
    
    # Команды для оценщиков
    evaluator_commands = base_commands + [
        BotCommand(command="finish_evaluation", description="✅ Завершить оценку"),
    ]
    
    # Команды для администраторов
    admin_commands = base_commands + [
        BotCommand(command="start_evaluation", description="📝 Начать новую оценку"),
        BotCommand(command="finish_evaluation", description="✅ Завершить оценку"),
        BotCommand(command="import_templates", description="📦 Импорт шаблонов из ZIP"),
        BotCommand(command="set_role", description="👤 Установить роль пользователю"),
        BotCommand(command="set_name", description="✏️ Установить имя пользователю"),
        BotCommand(command="list_users", description="📋 Список пользователей"),
        BotCommand(command="dispatch_all_user", description="📢 Рассылка всем"),
        BotCommand(command="close_all_dialogues", description="🚫 Закрыть все диалоги"),
    ]
    
    # Устанавливаем команды по умолчанию для всех пользователей
    await bot.set_my_commands(user_commands, scope=BotCommandScopeDefault())
    
    # Получаем всех пользователей из БД и устанавливаем команды по ролям
    async with SessionLocal() as session:
        # Операторы
        operators = await UserCRUD.get_users_by_role(session, "operator")
        for operator in operators:
            if operator.t_id:
                try:
                    await bot.set_my_commands(operator_commands, scope=BotCommandScopeChat(chat_id=operator.t_id))
                    logger.debug(f"Установлены команды оператора для {operator.t_id}")
                except Exception as e:
                    logger.warning(f"Не удалось установить команды для оператора {operator.t_id}: {e}")
        
        # Оценщики
        evaluators = await UserCRUD.get_users_by_role(session, "evaluator")
        for evaluator in evaluators:
            if evaluator.t_id:
                try:
                    await bot.set_my_commands(evaluator_commands, scope=BotCommandScopeChat(chat_id=evaluator.t_id))
                    logger.debug(f"Установлены команды оценщика для {evaluator.t_id}")
                except Exception as e:
                    logger.warning(f"Не удалось установить команды для оценщика {evaluator.t_id}: {e}")
    
    # Администраторы
    for admin_id in Env.ADMIN_IDS:
        try:
            await bot.set_my_commands(admin_commands, scope=BotCommandScopeChat(chat_id=admin_id))
            logger.debug(f"Установлены команды админа для {admin_id}")
        except Exception as e:
            logger.warning(f"Не удалось установить команды для админа {admin_id}: {e}")
    
    logger.info("Команды бота установлены для всех ролей")


async def in_start(bot: Bot):
    await set_bot_commands(bot)
    logger.info(f"Aiogram START bot: @{Env.BOT_NAME}, {Env.DATABASE_URL_asyncpg}")
    
    # Инициализируем пути к JSON шаблонам
    from bot.settings import TEMPLATES_DIR
    from bot.json_templates.template_loader import TemplateLoader
    from bot.json_evaluations.evaluation_handler import EvaluationHandler
    
    TemplateLoader.set_base_path(TEMPLATES_DIR)
    EvaluationHandler.set_base_path(TEMPLATES_DIR)
    logger.info(f"Templates directory: {TEMPLATES_DIR}")
    
    # Создаём тестовую оценку для разработки (если включён флаг)
    await seed_test_evaluation(bot)


async def in_stop():
    logger.info(f"Aiogram STOP  bot: @{Env.BOT_NAME}")


async def start_bot():
    if not Env.USE_POSTGRES:
        await init_db()
    storage = MemoryStorage()
    bot = Bot(token=Env.TG_MAIN_BOT_TOKEN,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    dp = Dispatcher(storage=storage)
    dp.startup.register(in_start)
    dp.shutdown.register(in_stop)
    dp.update.middleware.register(ReplyAction())
    register_bonus(dp)

    register_admin_panel_send_mail(dp)
    register_admin_panel_ban(dp)

    register_admin_panel_shortcuts(dp)
    register_admin_statistics(dp, bot)

    # await send_news(bot)
    register_question(dp)

    register_last_restart(dp)
    register_init(dp)

    register_estimation(dp)
    register_evaluation_chat(dp)

    register_admin_panel(dp)
    setup_dialogs(dp)

    register_map(dp)
    register_ai_assistant(dp)
    register_perplexity(dp)
    register_template_import(dp)  # Регистрируем ПЕРЕД forward, чтобы перехватывать ZIP архивы
    register_forward(dp)
    try:
        await dp.start_polling(bot)
    except TelegramNetworkError:
        logger.warning("Network Error")
    finally:
        await bot.session.close()
