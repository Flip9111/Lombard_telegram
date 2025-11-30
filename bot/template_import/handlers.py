"""
Обработчики для импорта шаблонов оценок из ZIP архивов через телеграм-бот.

Команды:
  - /import_templates - импорт шаблонов из ZIP архива
  - Принимает ZIP архив через документ (файл)
"""

from pathlib import Path
from tempfile import NamedTemporaryFile

from aiogram import Router, F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.enums import ContentType
from aiogram.filters import Command
from aiogram.types import Message
from loguru import logger
from sqlalchemy import select, func

from bot.database.database import SessionLocal, Category
from bot.database.item_template_loader import ItemTemplateLoader, ArchiveValidationError
from bot.json_evaluations.evaluation_handler import EvaluationHandler
from bot.json_templates.template_loader import TemplateLoader
from bot.utils.permissions import is_admin
from bot.settings import TEMPLATES_DIR

router = Router(name="template_import")


@router.message(Command("import_templates"))
async def cmd_import_templates(msg: Message):
    """Команда для импорта шаблонов из ZIP архива"""
    if not await is_admin(msg.from_user.id):
        await msg.answer("❌ Эта команда доступна только администраторам.")
        return
    
    await msg.answer(
        "📦 Отправьте ZIP архив с шаблонами оценок.\n\n"
        "Архив должен содержать:\n"
        "• Папку <code>categories/</code> с файлами <code>*.item.json</code>\n"
        "• Папку <code>photos/</code> (опционально)\n\n"
        "Ожидаю файл..."
    )


@router.message(F.content_type == ContentType.DOCUMENT, F.chat.type == "private")
async def handle_zip_archive(msg: Message):
    """Обработчик ZIP архивов с шаблонами"""
    logger.info(f"[IMPORT] ====== ОБРАБОТЧИК ZIP АРХИВОВ ВЫЗВАН ======")
    logger.info(f"[IMPORT] Получен документ от пользователя {msg.from_user.id} (@{msg.from_user.username})")
    logger.info(f"[IMPORT] Тип контента: {msg.content_type}")
    logger.info(f"[IMPORT] Тип чата: {msg.chat.type}")
    
    document = msg.document
    if not document:
        logger.warning("[IMPORT] ❌ Документ отсутствует в сообщении, пропускаем обработку")
        raise SkipHandler()
    
    # Проверяем, что это ZIP архив
    file_name = document.file_name or ""
    file_size = document.file_size or 0
    file_id = document.file_id
    mime_type = getattr(document, 'mime_type', None) or "неизвестен"
    
    logger.info(f"[IMPORT] Файл: {file_name}")
    logger.info(f"[IMPORT] MIME тип: {mime_type}")
    logger.info(f"[IMPORT] Размер: {file_size / 1024 / 1024:.2f} МБ ({file_size} байт)")
    logger.info(f"[IMPORT] File ID: {file_id}")
    
    # Проверяем тип файла (проверка будет после скачивания)
    if not file_name.lower().endswith('.zip') and not file_name.lower().endswith('.final.json'):
        logger.info(f"[IMPORT] Файл {file_name} не является ZIP архивом или финальной оценкой, пропускаем")
        raise SkipHandler()
    
    if file_name.lower().endswith('.zip'):
        logger.info(f"[IMPORT] ✓ Файл {file_name} распознан как ZIP архив")
    elif file_name.lower().endswith('.final.json'):
        logger.info(f"[IMPORT] ✓ Файл {file_name} распознан как финальная оценка (тип 3)")
    
    # Проверяем права доступа
    user_is_admin = await is_admin(msg.from_user.id)
    logger.info(f"[IMPORT] Пользователь {msg.from_user.id} - администратор: {user_is_admin}")
    
    if not user_is_admin:
        logger.warning(f"[IMPORT] ❌ Пользователь {msg.from_user.id} не имеет прав администратора")
        await msg.answer("❌ Импорт шаблонов доступен только администраторам.")
        return  # Не вызываем SkipHandler, так как уже ответили
    
    # Проверяем размер файла (максимум 100 МБ)
    max_size = 100 * 1024 * 1024  # 100 МБ
    if file_size > max_size:
        logger.warning(f"[IMPORT] ❌ Файл {file_name} слишком большой: {file_size / 1024 / 1024:.2f} МБ (максимум 100 МБ)")
        await msg.answer(
            f"❌ Файл слишком большой ({(file_size / 1024 / 1024):.2f} МБ).\n"
            f"Максимальный размер: 100 МБ."
        )
        return
    
    logger.info(f"[IMPORT] ✓ Размер файла в пределах допустимого")
    await msg.answer("📥 Скачиваю архив...")
    
    try:
        # Получаем бота для скачивания файла
        bot = msg.bot
        logger.info(f"[IMPORT] Получаю информацию о файле из Telegram...")
        
        # Скачиваем файл
        file_info = await bot.get_file(file_id)
        logger.info(f"[IMPORT] ✓ Информация о файле получена")
        logger.info(f"[IMPORT] Путь к файлу в Telegram: {file_info.file_path}")
        
        # Создаем временный файл
        logger.info(f"[IMPORT] Создаю временный файл для сохранения архива...")
        with NamedTemporaryFile(delete=False, suffix='.zip') as tmp_file:
            tmp_path = Path(tmp_file.name)
            logger.info(f"[IMPORT] Временный файл: {tmp_path}")
            
            # Скачиваем файл
            logger.info(f"[IMPORT] Скачиваю файл на диск...")
            await bot.download_file(file_info.file_path, tmp_path)
            logger.info(f"[IMPORT] ✓ Файл скачан: {tmp_path}")
            logger.info(f"[IMPORT] Размер скачанного файла: {tmp_path.stat().st_size} байт")
            
            # Проверяем тип файла после скачивания
            if file_name.lower().endswith('.final.json'):
                # Это финальная оценка (тип 3), обрабатываем ее
                await handle_final_evaluation(msg, tmp_path)
                tmp_path.unlink(missing_ok=True)
                logger.info(f"[IMPORT] Временный файл удален после обработки финальной оценки")
                return
            
            # Продолжаем обработку как ZIP архив (тип 1 - шаблоны)
        
        await msg.answer("🔍 Проверяю структуру архива...")
        logger.info(f"[IMPORT] Начинаю проверку структуры архива...")
        
        # Проверяем структуру архива
        is_valid, error_msg = ItemTemplateLoader.validate_archive_structure(tmp_path)
        
        if not is_valid:
            logger.error(f"[IMPORT] ❌ Ошибка валидации архива: {error_msg}")
            tmp_path.unlink(missing_ok=True)  # Удаляем временный файл
            logger.info(f"[IMPORT] Временный файл удален")
            await msg.answer(
                f"❌ <b>Ошибка валидации архива:</b>\n\n"
                f"{error_msg}\n\n"
                f"Архив должен содержать:\n"
                f"• Папку <code>categories/</code> с файлами <code>*.item.json</code>\n"
                f"• Папку <code>photos/</code> (опционально)"
            )
            return
        
        logger.info(f"[IMPORT] ✓ Структура архива корректна")
        await msg.answer("✅ Структура архива корректна. Начинаю импорт...")
        
        # Импортируем шаблоны
        logger.info(f"[IMPORT] Начинаю импорт шаблонов в БД...")
        async with SessionLocal() as db:
            imported_count, updated_count, errors = await ItemTemplateLoader.import_from_zip(
                db,
                tmp_path,
                validate_structure=False,  # Уже проверили
                sync_categories=True  # Синхронизируем категории
            )
        
        logger.info(f"[IMPORT] ✓ Импорт завершен")
        logger.info(f"[IMPORT] Результаты импорта:")
        logger.info(f"[IMPORT]   - Импортировано новых: {imported_count}")
        logger.info(f"[IMPORT]   - Обновлено существующих: {updated_count}")
        logger.info(f"[IMPORT]   - Всего обработано: {imported_count + updated_count}")
        
        # Получаем информацию о категориях (синхронизация уже выполнена в import_from_zip)
        async with SessionLocal() as db:
            stmt = select(func.count(Category.id))
            result = await db.execute(stmt)
            total_cats = result.scalar_one() or 0
        
        logger.info(f"[IMPORT] Всего категорий в БД: {total_cats}")
        
        if errors:
            error_count = len(errors)
            logger.warning(f"[IMPORT] ⚠️ Обнаружено ошибок: {error_count}")
            for i, error in enumerate(errors[:10], 1):
                logger.warning(f"[IMPORT]   Ошибка {i}: {error}")
            if error_count > 10:
                logger.warning(f"[IMPORT]   ... и еще {error_count - 10} ошибок")
        
        # Удаляем временный файл
        logger.info(f"[IMPORT] Удаляю временный файл...")
        tmp_path.unlink(missing_ok=True)
        logger.info(f"[IMPORT] ✓ Временный файл удален")
        
        # Формируем ответ
        result_text = (
            f"✅ <b>Импорт завершен</b>\n\n"
            f"📥 Импортировано новых: <b>{imported_count}</b>\n"
            f"🔄 Обновлено существующих: <b>{updated_count}</b>\n"
            f"📊 Всего обработано: <b>{imported_count + updated_count}</b>\n\n"
            f"📁 Категории синхронизированы: <b>{total_cats}</b> категорий"
        )
        
        # Добавляем информацию о удаленных базовых шаблонах, если они были удалены
        # (это происходит автоматически при delete_old_typical=True)
        
        if errors:
            error_count = len(errors)
            result_text += f"\n\n⚠️ Ошибок: <b>{error_count}</b>"
            
            # Показываем первые 10 ошибок
            error_preview = "\n".join([f"• {err}" for err in errors[:10]])
            if error_count > 10:
                error_preview += f"\n... и еще {error_count - 10} ошибок"
            
            result_text += f"\n\n<code>{error_preview}</code>"
        
        logger.info(f"[IMPORT] ✅ Импорт полностью завершен")
        await msg.answer(result_text)
    
    except ArchiveValidationError as e:
        logger.error(f"[IMPORT] ❌ Исключение ArchiveValidationError: {e}")
        if 'tmp_path' in locals():
            logger.info(f"[IMPORT] Удаляю временный файл после ошибки...")
            tmp_path.unlink(missing_ok=True)
        await msg.answer(
            f"❌ <b>Ошибка валидации архива:</b>\n\n<code>{str(e)}</code>"
        )
    
    except Exception as e:
        logger.exception(f"[IMPORT] ❌ Неожиданная ошибка при импорте: {e}")
        if 'tmp_path' in locals():
            logger.info(f"[IMPORT] Удаляю временный файл после ошибки...")
            tmp_path.unlink(missing_ok=True)
        await msg.answer(
            f"❌ <b>Ошибка импорта:</b>\n\n<code>{str(e)}</code>"
        )


# Удален обработчик handle_other_documents - он перехватывал все документы
# ZIP архивы обрабатываются выше, остальные документы обрабатываются другими модулями


async def handle_final_evaluation(msg: Message, file_path: Path):
    """Обработчик входящих JSON файлов финальных оценок (тип 3)"""
    logger.info(f"[FINAL_EVAL] Обрабатываю финальную оценку: {file_path}")
    
    try:
        # Загружаем финальную оценку
        final_data = EvaluationHandler.load_final_evaluation(file_path)
        if not final_data:
            logger.error(f"[FINAL_EVAL] ❌ Не удалось загрузить финальную оценку из {file_path}")
            await msg.answer(
                "❌ <b>Ошибка:</b> Файл не является корректной финальной оценкой (тип 3)."
            )
            return
        
        # Сохраняем финальную оценку
        saved_path = EvaluationHandler.save_final_evaluation(final_data)
        if not saved_path:
            logger.error(f"[FINAL_EVAL] ❌ Не удалось сохранить финальную оценку")
            await msg.answer("❌ <b>Ошибка:</b> Не удалось сохранить финальную оценку.")
            return
        
        logger.info(f"[FINAL_EVAL] ✓ Финальная оценка сохранена: {saved_path}")
        
        # Обрабатываем финальную оценку и готовим для оценщика
        hint_data = EvaluationHandler.process_final_evaluation(final_data)
        
        # Отправляем оценщику подсказку
        evaluation_id = hint_data.get("evaluation_id")
        suggested_price = hint_data.get("suggested_price_rub")
        similar_cases = hint_data.get("similar_cases", [])
        is_combined = hint_data.get("is_combined_case", False)
        
        # Формируем сообщение для оценщика
        message_text = (
            f"📋 <b>Финальная оценка (ID: {evaluation_id})</b>\n\n"
        )
        
        if suggested_price is not None:
            message_text += f"💡 Предварительная оценка: <b>{suggested_price:.2f} руб.</b>\n"
        else:
            message_text += "💡 Предварительная оценка не рассчитана\n"
        
        if is_combined:
            message_text += "⚠️ <b>Сборный случай</b> (комбинация нескольких оценок)\n\n"
        
        if similar_cases:
            message_text += f"📊 Похожие случаи ({len(similar_cases)}):\n"
            for case in similar_cases[:5]:  # Показываем первые 5
                date_str = case.get("date", "Неизвестно")
                price = case.get("final_price", "Неизвестно")
                similarity = case.get("similarity_score", 0)
                message_text += f"• {date_str}: {price} руб. (похожесть: {similarity:.0%})\n"
            message_text += "\n"
        
        message_text += "✅ Оценка готова к согласованию с возможностью корректировок."
        
        logger.info(f"[FINAL_EVAL] ✓ Финальная оценка обработана и отправлена оценщику")
        await msg.answer(message_text)
        
    except Exception as e:
        logger.exception(f"[FINAL_EVAL] ❌ Ошибка обработки финальной оценки: {e}")
        await msg.answer(
            f"❌ <b>Ошибка обработки финальной оценки:</b>\n\n<code>{str(e)}</code>"
        )


def register_handlers(dp):
    """Регистрация обработчиков"""
    dp.include_router(router)

