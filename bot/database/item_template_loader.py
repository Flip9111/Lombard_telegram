"""
Модуль для загрузки и кеширования JSON шаблонов из структуры categories/

Структура:
  - Распаковка ZIP архива
  - Загрузка всех *.item.json файлов из categories/
  - Кеширование в БД (таблица item_templates)
  - Поиск шаблонов по категории и названию
  - Поддержка типовых шаблонов (is_typical_template)
  - Синхронизация категорий из структуры папок в таблицу categories
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from decimal import Decimal

from loguru import logger
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.database import ItemTemplate, Category


class ArchiveValidationError(Exception):
    """Ошибка валидации структуры архива"""
    pass


class ItemTemplateLoader:
    """Загрузчик и менеджер JSON шаблонов товаров"""
    
    REQUIRED_ROOT_DIRS = ["categories"]  # Обязательные папки в корне архива
    OPTIONAL_ROOT_DIRS = ["photos"]  # Опциональные папки
    
    @staticmethod
    async def sync_categories_from_templates(db: AsyncSession) -> Tuple[int, int]:
        """
        Синхронизирует категории из шаблонов в таблицу categories.
        
        Извлекает все уникальные пути категорий из item_templates и создает
        иерархическую структуру в таблице categories.
        
        Args:
            db: Сессия БД
        
        Returns:
            Tuple[int, int]: (создано новых, всего категорий)
        """
        logger.info(f"[SYNC] Начинаю синхронизацию категорий из шаблонов...")
        
        # Получаем все уникальные пути категорий из шаблонов
        stmt = select(ItemTemplate.category_path).distinct()
        result = await db.execute(stmt)
        category_paths = [row[0] for row in result.all()]
        
        logger.info(f"[SYNC] Найдено уникальных путей категорий: {len(category_paths)}")
        
        # Создаем словарь для хранения созданных категорий {путь: Category}
        created_categories: Dict[str, Category] = {}
        created_count = 0
        
        for category_path in category_paths:
            if not category_path:
                continue
            
            # Разбиваем путь на части: "Техника/Телефоны/iPhone" -> ["Техника", "Телефоны", "iPhone"]
            parts = [p.strip() for p in category_path.split("/") if p.strip()]
            
            if not parts:
                continue
            
            # Создаем категории по иерархии
            current_path = ""
            parent_id = None
            
            for i, part in enumerate(parts):
                # Формируем текущий путь
                if current_path:
                    current_path += "/" + part
                else:
                    current_path = part
                
                # Проверяем, существует ли уже категория с таким путем
                if current_path in created_categories:
                    parent_id = created_categories[current_path].id
                    continue
                
                # Ищем существующую категорию в БД
                # Сначала ищем по имени и parent_id
                stmt = select(Category).where(
                    Category.name == part,
                    Category.parent_id == parent_id
                )
                result = await db.execute(stmt)
                existing = result.scalars().first()
                
                if existing:
                    logger.debug(f"[SYNC] Категория '{current_path}' уже существует (ID: {existing.id})")
                    created_categories[current_path] = existing
                    parent_id = existing.id
                else:
                    # Создаем новую категорию напрямую (без commit, будет в конце)
                    logger.info(f"[SYNC] Создаю категорию: '{current_path}' (родитель: {parent_id})")
                    new_category = Category(
                        name=part,
                        parent_id=parent_id
                    )
                    db.add(new_category)
                    await db.flush()  # Сохраняем изменения в БД, но не коммитим транзакцию
                    created_categories[current_path] = new_category
                    parent_id = new_category.id
                    created_count += 1
        
        # Коммитим все созданные категории одним запросом
        if created_count > 0:
            try:
                await db.commit()
                logger.info(f"[SYNC] ✓ Все категории сохранены в БД (создано: {created_count})")
            except IntegrityError as e:
                await db.rollback()
                logger.warning(f"[SYNC] ⚠️ Ошибка при сохранении категорий (возможно, дубликаты): {e}")
                # Пересчитываем реальное количество существующих категорий
                all_existing = set()
                for category_path in category_paths:
                    if not category_path:
                        continue
                    parts = [p.strip() for p in category_path.split("/") if p.strip()]
                    for part in parts:
                        all_existing.add(part)
                
                # Проверяем, сколько из них действительно есть в БД
                for name in all_existing:
                    stmt = select(Category).where(Category.name == name)
                    result = await db.execute(stmt)
                    if result.scalars().first():
                        created_count += 1
        else:
            logger.info(f"[SYNC] Новых категорий для создания нет")
        
        # Получаем общее количество категорий
        stmt = select(Category)
        result = await db.execute(stmt)
        total_categories = len(list(result.scalars().all()))
        
        logger.info(f"[SYNC] ✓ Синхронизация завершена: создано новых категорий: {created_count}, всего категорий в БД: {total_categories}")
        return created_count, total_categories
    
    @staticmethod
    async def _delete_old_typical_templates(db: AsyncSession) -> int:
        """
        Удаляет все старые базовые шаблоны (is_typical_template=True) из БД.
        
        Args:
            db: Сессия БД
        
        Returns:
            int: Количество удаленных шаблонов
        """
        from sqlalchemy import delete
        
        # Подсчитываем количество перед удалением
        stmt = select(ItemTemplate).where(ItemTemplate.is_typical_template == True)
        result = await db.execute(stmt)
        typical_templates = result.scalars().all()
        count = len(typical_templates)
        
        if count > 0:
            # Удаляем все базовые шаблоны
            delete_stmt = delete(ItemTemplate).where(ItemTemplate.is_typical_template == True)
            await db.execute(delete_stmt)
            await db.commit()
            logger.info(f"[LOADER] Удалено базовых шаблонов: {count}")
        
        return count
    
    @staticmethod
    async def _delete_templates_from_categories(db: AsyncSession, category_paths: set[str]) -> int:
        """
        Удаляет все шаблоны из указанных категорий.
        
        Args:
            db: Сессия БД
            category_paths: Множество путей категорий для удаления
        
        Returns:
            int: Количество удаленных шаблонов
        """
        from sqlalchemy import delete, or_
        
        if not category_paths:
            return 0
        
        # Подсчитываем количество перед удалением
        conditions = [ItemTemplate.category_path == path for path in category_paths]
        stmt = select(ItemTemplate).where(or_(*conditions))
        result = await db.execute(stmt)
        templates = result.scalars().all()
        count = len(templates)
        
        if count > 0:
            # Удаляем все шаблоны из этих категорий
            delete_stmt = delete(ItemTemplate).where(or_(*conditions))
            await db.execute(delete_stmt)
            await db.commit()
            logger.info(f"[LOADER] Удалено шаблонов из категорий: {count}")
        
        return count
    
    @staticmethod
    async def _delete_non_typical_templates_from_categories(db: AsyncSession, category_paths: set[str]) -> int:
        """
        Удаляет все НЕ типовые шаблоны из указанных категорий.
        Типовые шаблоны не удаляются (они уже удалены отдельно).
        
        Args:
            db: Сессия БД
            category_paths: Множество путей категорий для удаления
        
        Returns:
            int: Количество удаленных шаблонов
        """
        from sqlalchemy import delete, or_, and_
        
        if not category_paths:
            return 0
        
        # Подсчитываем количество перед удалением (только не типовые)
        category_conditions = [ItemTemplate.category_path == path for path in category_paths]
        stmt = select(ItemTemplate).where(
            or_(*category_conditions),
            ItemTemplate.is_typical_template == False
        )
        result = await db.execute(stmt)
        templates = result.scalars().all()
        count = len(templates)
        
        if count > 0:
            # Удаляем только не типовые шаблоны из этих категорий
            delete_stmt = delete(ItemTemplate).where(
                or_(*category_conditions),
                ItemTemplate.is_typical_template == False
            )
            await db.execute(delete_stmt)
            await db.commit()
            logger.info(f"[LOADER] Удалено обычных (не типовых) шаблонов из категорий: {count}")
        
        return count
    
    @staticmethod
    def validate_archive_structure(zip_path: Path | str) -> Tuple[bool, Optional[str]]:
        """
        Проверяет структуру ZIP архива.
        
        Args:
            zip_path: Путь к ZIP архиву
        
        Returns:
            Tuple[bool, Optional[str]]: (валидно, сообщение_об_ошибке)
        
        Требования:
          - В архиве должна быть папка categories/
          - Папка photos/ опциональна
        """
        zip_path = Path(zip_path)
        logger.info(f"[VALIDATE] Начинаю проверку архива: {zip_path}")
        
        if not zip_path.exists():
            error_msg = f"Архив не найден: {zip_path}"
            logger.error(f"[VALIDATE] ❌ {error_msg}")
            return False, error_msg
        
        if not zip_path.suffix.lower() == ".zip":
            error_msg = f"Файл не является ZIP архивом: {zip_path}"
            logger.error(f"[VALIDATE] ❌ {error_msg}")
            return False, error_msg
        
        logger.info(f"[VALIDATE] ✓ Файл является ZIP архивом")
        
        try:
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                # Получаем список всех файлов и папок
                all_files = zip_ref.namelist()
                logger.info(f"[VALIDATE] Всего файлов в архиве: {len(all_files)}")
                
                # Извлекаем корневые папки
                root_dirs = set()
                for file_path in all_files:
                    # Убираем ведущий слэш и получаем первый элемент пути
                    parts = file_path.lstrip('/').split('/')
                    if parts[0]:
                        root_dirs.add(parts[0])
                
                logger.info(f"[VALIDATE] Корневые папки в архиве: {', '.join(sorted(root_dirs)) if root_dirs else 'нет'}")
                
                # Проверяем наличие обязательных папок
                missing_dirs = []
                for required_dir in ItemTemplateLoader.REQUIRED_ROOT_DIRS:
                    if required_dir not in root_dirs:
                        missing_dirs.append(required_dir)
                
                if missing_dirs:
                    error_msg = (
                        f"В архиве отсутствуют обязательные папки: {', '.join(missing_dirs)}\n"
                        f"Найдены корневые папки: {', '.join(sorted(root_dirs)) if root_dirs else 'нет'}"
                    )
                    logger.error(f"[VALIDATE] ❌ {error_msg}")
                    return False, error_msg
                
                logger.info(f"[VALIDATE] ✓ Обязательные папки найдены: {', '.join(ItemTemplateLoader.REQUIRED_ROOT_DIRS)}")
                
                # Проверяем, что в categories/ есть хотя бы один .item.json файл
                item_files = [
                    f for f in all_files 
                    if f.startswith('categories/') and f.endswith('.item.json')
                ]
                
                logger.info(f"[VALIDATE] Найдено файлов *.item.json в categories/: {len(item_files)}")
                if item_files:
                    logger.info(f"[VALIDATE] Первые 5 файлов: {', '.join(item_files[:5])}")
                
                if not item_files:
                    error_msg = "В папке categories/ не найдено файлов *.item.json"
                    logger.error(f"[VALIDATE] ❌ {error_msg}")
                    return False, error_msg
                
                logger.info(f"[VALIDATE] ✓ Валидация структуры архива успешна")
                return True, None
        
        except zipfile.BadZipFile as e:
            error_msg = f"Архив поврежден или не является корректным ZIP файлом: {zip_path}"
            logger.exception(f"[VALIDATE] ❌ {error_msg}: {e}")
            return False, error_msg
        except Exception as e:
            error_msg = f"Ошибка проверки архива: {e}"
            logger.exception(f"[VALIDATE] ❌ {error_msg}")
            return False, error_msg
    
    @staticmethod
    def _extract_category_path(file_path: Path, archive_root: Path) -> str:
        """
        Извлекает путь категории из пути к файлу.
        
        Пример:
          file_path: archive_root/categories/Техника/Телефоны/iPhone/item.item.json
          Результат: "Техника/Телефоны/iPhone"
        """
        try:
            # Получаем относительный путь от archive_root/categories
            categories_dir = archive_root / "categories"
            relative = file_path.relative_to(categories_dir)
            # Убираем имя файла, оставляем только путь папок
            category_path = str(relative.parent).replace("\\", "/")
            return category_path
        except ValueError:
            # Если файл не в categories/, возвращаем пустую строку
            return ""
    
    @staticmethod
    def _load_json_file(file_path: Path) -> Optional[Dict[str, Any]]:
        """Загружает JSON файл"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            logger.error(f"[LOADER] Ошибка загрузки JSON файла {file_path}: {e}")
            return None
    
    @staticmethod
    def _extract_template_fields(template_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Извлекает поля для кеширования из полного JSON шаблона.
        
        Возвращает словарь с полями:
          - object_id
          - schema_version
          - title
          - is_typical_template
          - base_price_rub
          - model
          - brand
        """
        basic_info = template_data.get("basic_info", {})
        
        return {
            "object_id": template_data.get("object_id"),
            "schema_version": template_data.get("schema_version", "2.0"),
            "title": basic_info.get("title", ""),
            "is_typical_template": template_data.get("is_typical_template", False),
            "base_price_rub": basic_info.get("base_price_rub"),
            "model": basic_info.get("model"),
            "brand": basic_info.get("brand"),
        }
    
    @staticmethod
    async def import_from_zip(
        db: AsyncSession,
        zip_path: Path,
        extract_to: Optional[Path] = None,
        validate_structure: bool = True,
        sync_categories: bool = True,
        delete_old_typical: bool = True
    ) -> tuple[int, int, List[str]]:
        """
        Импортирует шаблоны из ZIP архива.
        
        Args:
            db: Сессия БД
            zip_path: Путь к ZIP архиву
            extract_to: Директория для распаковки (по умолчанию: временная)
            validate_structure: Проверять ли структуру архива перед импортом
            sync_categories: Синхронизировать ли категории в таблицу categories после импорта
            delete_old_typical: Удалять ли старые базовые шаблоны (is_typical_template=True) перед импортом
        
        Returns:
            Tuple[int, int, List[str]]: (количество импортированных, количество обновленных, список ошибок)
        """
        zip_path = Path(zip_path)
        logger.info(f"[LOADER] Начинаю импорт из архива: {zip_path}")
        
        # Валидация структуры архива
        if validate_structure:
            logger.info(f"[LOADER] Проверяю структуру архива...")
            is_valid, error_msg = ItemTemplateLoader.validate_archive_structure(zip_path)
            if not is_valid:
                logger.error(f"[LOADER] ❌ Архив не прошел валидацию: {error_msg}")
                raise ArchiveValidationError(error_msg)
            logger.info(f"[LOADER] ✓ Структура архива валидна")
        
        if extract_to is None:
            extract_to = zip_path.parent / f"{zip_path.stem}_extracted"
        
        extract_to = Path(extract_to)
        logger.info(f"[LOADER] Директория для распаковки: {extract_to}")
        extract_to.mkdir(parents=True, exist_ok=True)
        
        # Собираем список категорий из архива для удаления старых шаблонов
        category_paths_in_archive = set()
        try:
            # Пробуем открыть архив с правильной кодировкой
            try:
                zip_ref = zipfile.ZipFile(zip_path, 'r', metadata_encoding='utf-8')
            except (TypeError, ValueError):
                zip_ref = zipfile.ZipFile(zip_path, 'r')
            
            with zip_ref:
                all_files = zip_ref.namelist()
                for file_path in all_files:
                    if file_path.startswith('categories/') and file_path.endswith('.item.json'):
                        # Извлекаем путь категории из пути файла
                        # categories/Техника/Телефоны/file.item.json -> Техника/Телефоны
                        # Нормализуем разделители пути
                        normalized_path = file_path.replace('\\', '/')
                        if normalized_path.startswith('categories/'):
                            relative_path = normalized_path[len('categories/'):]
                            parts = relative_path.split('/')
                            if len(parts) > 1:
                                category_path = '/'.join(parts[:-1])  # Убираем имя файла
                                if category_path:  # Не добавляем пустые пути
                                    category_paths_in_archive.add(category_path)
        except Exception as e:
            logger.warning(f"[LOADER] Не удалось собрать список категорий из архива: {e}")
        
        logger.info(f"[LOADER] Найдено категорий в архиве для очистки: {len(category_paths_in_archive)}")
        if category_paths_in_archive:
            logger.info(f"[LOADER] Категории: {', '.join(sorted(list(category_paths_in_archive)[:10]))}")
            if len(category_paths_in_archive) > 10:
                logger.info(f"[LOADER] ... и еще {len(category_paths_in_archive) - 10} категорий")
        
        # Удаляем старые базовые шаблоны перед импортом
        if delete_old_typical:
            logger.info(f"[LOADER] Удаляю старые базовые шаблоны (is_typical_template=True)...")
            deleted_count = await ItemTemplateLoader._delete_old_typical_templates(db)
            logger.info(f"[LOADER] ✓ Удалено старых базовых шаблонов: {deleted_count}")
            
            # Также удаляем все НЕ типовые шаблоны из категорий, которые есть в архиве
            # Типовые шаблоны уже удалены выше, поэтому удаляем только обычные
            # Это гарантирует, что старые шаблоны будут заменены новыми
            if category_paths_in_archive:
                logger.info(f"[LOADER] Удаляю все обычные (не типовые) шаблоны из категорий архива для полной замены...")
                deleted_cat_count = await ItemTemplateLoader._delete_non_typical_templates_from_categories(db, category_paths_in_archive)
                logger.info(f"[LOADER] ✓ Удалено обычных шаблонов из категорий архива: {deleted_cat_count}")
        
        imported_count = 0
        updated_count = 0
        errors = []
        
        try:
            # Распаковка архива
            logger.info(f"[LOADER] Распаковываю архив...")
            # Используем metadata_encoding для правильной обработки имен файлов с кириллицей
            # Python 3.11+ поддерживает metadata_encoding, для старых версий используем fallback
            try:
                # Пробуем UTF-8 (стандарт для современных ZIP)
                with zipfile.ZipFile(zip_path, 'r', metadata_encoding='utf-8') as zip_ref:
                    file_list = zip_ref.namelist()
                    logger.info(f"[LOADER] Файлов в архиве: {len(file_list)}")
                    zip_ref.extractall(extract_to)
            except (TypeError, ValueError):
                # Fallback для старых версий Python или архивов с другой кодировкой
                # Пробуем CP866 (DOS кодировка) или CP1251 (Windows кодировка)
                logger.warning(f"[LOADER] UTF-8 не сработал, пробую альтернативные кодировки...")
                for encoding in ['cp866', 'cp1251', 'utf-8']:
                    try:
                        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                            file_list = zip_ref.namelist()
                            # Пробуем декодировать имена файлов
                            decoded_files = []
                            for f in file_list:
                                try:
                                    if isinstance(f, bytes):
                                        decoded_files.append(f.decode(encoding))
                                    else:
                                        decoded_files.append(f)
                                except (UnicodeDecodeError, AttributeError):
                                    decoded_files.append(f)
                            logger.info(f"[LOADER] Файлов в архиве: {len(file_list)} (кодировка: {encoding})")
                            zip_ref.extractall(extract_to)
                            break
                    except Exception as e:
                        logger.warning(f"[LOADER] Кодировка {encoding} не подошла: {e}")
                        continue
                else:
                    # Если ничего не помогло, используем стандартный способ
                    logger.warning(f"[LOADER] Использую стандартную обработку без указания кодировки")
                    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                        file_list = zip_ref.namelist()
                        logger.info(f"[LOADER] Файлов в архиве: {len(file_list)}")
                        zip_ref.extractall(extract_to)
            logger.info(f"[LOADER] ✓ Архив распакован в {extract_to}")
            
            # Поиск всех *.item.json файлов
            categories_dir = extract_to / "categories"
            if not categories_dir.exists():
                error_msg = f"Папка categories/ не найдена в архиве"
                logger.error(f"[LOADER] ❌ {error_msg}")
                errors.append(error_msg)
                return 0, 0, errors
            
            logger.info(f"[LOADER] Ищу файлы *.item.json в {categories_dir}...")
            item_files = list(categories_dir.rglob("*.item.json"))
            logger.info(f"[LOADER] Найдено файлов шаблонов: {len(item_files)}")
            
            if not item_files:
                error_msg = f"В папке categories/ не найдено файлов *.item.json"
                logger.error(f"[LOADER] ❌ {error_msg}")
                errors.append(error_msg)
                return 0, 0, errors
            
            for idx, item_file in enumerate(item_files, 1):
                try:
                    logger.info(f"[LOADER] [{idx}/{len(item_files)}] Обрабатываю файл: {item_file.name}")
                    logger.info(f"[LOADER]   Полный путь: {item_file}")
                    
                    # Загрузка JSON
                    template_data = ItemTemplateLoader._load_json_file(item_file)
                    if template_data is None:
                        error_msg = f"Не удалось загрузить {item_file.name}"
                        logger.error(f"[LOADER]   ❌ {error_msg}")
                        errors.append(error_msg)
                        continue
                    
                    logger.info(f"[LOADER]   ✓ JSON файл загружен")
                    
                    # Извлечение полей
                    fields = ItemTemplateLoader._extract_template_fields(template_data)
                    logger.info(f"[LOADER]   object_id: {fields['object_id']}")
                    logger.info(f"[LOADER]   title: {fields['title']}")
                    logger.info(f"[LOADER]   is_typical_template: {fields['is_typical_template']}")
                    if fields['is_typical_template']:
                        logger.info(f"[LOADER]   ⚠️ ВНИМАНИЕ: Это типовой шаблон!")
                    logger.info(f"[LOADER]   base_price_rub: {fields['base_price_rub']}")
                    logger.info(f"[LOADER]   model: {fields['model']}")
                    logger.info(f"[LOADER]   brand: {fields['brand']}")
                    
                    # Валидация обязательных полей
                    if not fields["object_id"]:
                        error_msg = f"В файле {item_file.name} отсутствует object_id"
                        logger.error(f"[LOADER]   ❌ {error_msg}")
                        errors.append(error_msg)
                        continue
                    
                    if not fields["title"]:
                        error_msg = f"В файле {item_file.name} отсутствует title в basic_info"
                        logger.error(f"[LOADER]   ❌ {error_msg}")
                        errors.append(error_msg)
                        continue
                    
                    category_path = ItemTemplateLoader._extract_category_path(item_file, extract_to)
                    logger.info(f"[LOADER]   category_path: {category_path}")
                    
                    # Поиск существующего шаблона по object_id
                    logger.info(f"[LOADER]   Ищу существующий шаблон в БД по object_id: {fields['object_id']}...")
                    stmt = select(ItemTemplate).where(
                        ItemTemplate.object_id == fields["object_id"]
                    )
                    result = await db.execute(stmt)
                    existing = result.scalars().first()
                    
                    if existing:
                        logger.info(f"[LOADER]   Найден существующий шаблон: ID={existing.id}, title={existing.title}, is_typical={existing.is_typical_template}")
                    else:
                        logger.info(f"[LOADER]   Шаблон с object_id={fields['object_id']} не найден, будет создан новый")
                    
                    if existing:
                        # Обновление существующего
                        logger.info(f"[LOADER]   ✓ Найден существующий шаблон (ID: {existing.id}), обновляю...")
                        existing.template_data = template_data
                        existing.category_path = category_path
                        existing.schema_version = fields["schema_version"]
                        existing.title = fields["title"]
                        existing.is_typical_template = fields["is_typical_template"]
                        existing.base_price_rub = fields["base_price_rub"]
                        existing.model = fields["model"]
                        existing.brand = fields["brand"]
                        existing.file_path = str(item_file.relative_to(extract_to))
                        updated_count += 1
                        logger.info(f"[LOADER]   ✓ Шаблон обновлен")
                    else:
                        # Создание нового
                        template_type = "типовой" if fields["is_typical_template"] else "обычный"
                        logger.info(f"[LOADER]   Создаю новый {template_type} шаблон...")
                        new_template = ItemTemplate(
                            object_id=fields["object_id"],
                            schema_version=fields["schema_version"],
                            category_path=category_path,
                            title=fields["title"],
                            is_typical_template=fields["is_typical_template"],
                            base_price_rub=fields["base_price_rub"],
                            model=fields["model"],
                            brand=fields["brand"],
                            template_data=template_data,
                            file_path=str(item_file.relative_to(extract_to)),
                        )
                        db.add(new_template)
                        imported_count += 1
                        logger.info(f"[LOADER]   ✓ Новый {template_type} шаблон добавлен в БД (object_id={fields['object_id']}, category_path={category_path})")
                
                except Exception as e:
                    error_msg = f"Ошибка обработки {item_file.name}: {e}"
                    logger.exception(f"[LOADER]   ❌ {error_msg}")
                    errors.append(error_msg)
            
            logger.info(f"[LOADER] Сохраняю изменения в БД...")
            await db.commit()
            logger.info(f"[LOADER] ✓ Изменения сохранены")
            
            # Синхронизация категорий
            if sync_categories:
                logger.info(f"[LOADER] Начинаю синхронизацию категорий...")
                created_cats, total_cats = await ItemTemplateLoader.sync_categories_from_templates(db)
                logger.info(f"[LOADER] ✓ Синхронизация категорий завершена: создано {created_cats}, всего {total_cats}")
            
        except ArchiveValidationError:
            await db.rollback()
            raise
        except Exception as e:
            await db.rollback()
            error_msg = f"Ошибка импорта архива: {e}"
            logger.exception(f"[LOADER] ❌ {error_msg}")
            errors.append(error_msg)
        
        return imported_count, updated_count, errors
    
    @staticmethod
    async def import_from_directory(
        db: AsyncSession,
        categories_dir: Path,
        sync_categories: bool = True
    ) -> tuple[int, int, List[str]]:
        """
        Импортирует шаблоны из директории categories/.
        
        Args:
            db: Сессия БД
            categories_dir: Путь к папке categories/
            sync_categories: Синхронизировать ли категории в таблицу categories после импорта
        
        Returns:
            Tuple[int, int, List[str]]: (количество импортированных, количество обновленных, список ошибок)
        """
        categories_dir = Path(categories_dir)
        if not categories_dir.exists():
            return 0, 0, [f"Директория {categories_dir} не существует"]
        
        imported_count = 0
        updated_count = 0
        errors = []
        
        # Поиск всех *.item.json файлов
        item_files = list(categories_dir.rglob("*.item.json"))
        
        if not item_files:
            return 0, 0, [f"В директории {categories_dir} не найдено файлов *.item.json"]
        
        for item_file in item_files:
            try:
                # Загрузка JSON
                template_data = ItemTemplateLoader._load_json_file(item_file)
                if template_data is None:
                    errors.append(f"Не удалось загрузить {item_file.name}")
                    continue
                
                # Извлечение полей
                fields = ItemTemplateLoader._extract_template_fields(template_data)
                
                # Валидация обязательных полей
                if not fields["object_id"]:
                    errors.append(f"В файле {item_file.name} отсутствует object_id")
                    continue
                
                if not fields["title"]:
                    errors.append(f"В файле {item_file.name} отсутствует title в basic_info")
                    continue
                
                category_path = ItemTemplateLoader._extract_category_path(item_file, categories_dir.parent)
                
                # Поиск существующего шаблона
                stmt = select(ItemTemplate).where(
                    ItemTemplate.object_id == fields["object_id"]
                )
                result = await db.execute(stmt)
                existing = result.scalars().first()
                
                if existing:
                    # Обновление существующего
                    existing.template_data = template_data
                    existing.category_path = category_path
                    existing.schema_version = fields["schema_version"]
                    existing.title = fields["title"]
                    existing.is_typical_template = fields["is_typical_template"]
                    existing.base_price_rub = fields["base_price_rub"]
                    existing.model = fields["model"]
                    existing.brand = fields["brand"]
                    existing.file_path = str(item_file)
                    updated_count += 1
                else:
                    # Создание нового
                    new_template = ItemTemplate(
                        object_id=fields["object_id"],
                        schema_version=fields["schema_version"],
                        category_path=category_path,
                        title=fields["title"],
                        is_typical_template=fields["is_typical_template"],
                        base_price_rub=fields["base_price_rub"],
                        model=fields["model"],
                        brand=fields["brand"],
                        template_data=template_data,
                        file_path=str(item_file),
                    )
                    db.add(new_template)
                    imported_count += 1
            
            except Exception as e:
                errors.append(f"Ошибка обработки {item_file.name}: {e}")
        
        try:
            await db.commit()
            
            # Синхронизация категорий
            if sync_categories:
                await ItemTemplateLoader.sync_categories_from_templates(db)
        
        except Exception as e:
            await db.rollback()
            errors.append(f"Ошибка коммита: {e}")
        
        return imported_count, updated_count, errors
    
    @staticmethod
    async def find_by_title(
        db: AsyncSession,
        category_path: str,
        title: str
    ) -> Optional[ItemTemplate]:
        """
        Поиск шаблона по категории и названию.
        
        Args:
            db: Сессия БД
            category_path: Путь категории (например: "Техника/Телефоны/iPhone")
            title: Название товара
        
        Returns:
            ItemTemplate или None
        """
        # Сначала ищем точное совпадение
        stmt = select(ItemTemplate).where(
            ItemTemplate.category_path == category_path,
            ItemTemplate.title == title
        )
        result = await db.execute(stmt)
        template = result.scalars().first()
        
        if template:
            return template
        
        # Если не найден, ищем типовой шаблон в этой категории
        stmt = select(ItemTemplate).where(
            ItemTemplate.category_path == category_path,
            ItemTemplate.is_typical_template == True
        ).order_by(ItemTemplate.id)
        result = await db.execute(stmt)
        template = result.scalars().first()
        
        if template:
            return template
        
        # Если не найден, ищем типовой шаблон в родительских категориях
        path_parts = category_path.split("/")
        for i in range(len(path_parts) - 1, 0, -1):
            parent_path = "/".join(path_parts[:i])
            stmt = select(ItemTemplate).where(
                ItemTemplate.category_path == parent_path,
                ItemTemplate.is_typical_template == True
            ).order_by(ItemTemplate.id)
            result = await db.execute(stmt)
            template = result.scalars().first()
            if template:
                return template
        
        return None
    
    @staticmethod
    async def get_by_object_id(
        db: AsyncSession,
        object_id: str
    ) -> Optional[ItemTemplate]:
        """Получить шаблон по object_id (UUID)"""
        stmt = select(ItemTemplate).where(ItemTemplate.object_id == object_id)
        result = await db.execute(stmt)
        return result.scalars().first()
    
    @staticmethod
    async def list_by_category(
        db: AsyncSession,
        category_path: str,
        include_typical: bool = True
    ) -> List[ItemTemplate]:
        """Получить все шаблоны в категории"""
        conditions = [ItemTemplate.category_path == category_path]
        if not include_typical:
            conditions.append(ItemTemplate.is_typical_template == False)
        
        stmt = select(ItemTemplate).where(*conditions).order_by(
            ItemTemplate.is_typical_template,
            ItemTemplate.title
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
    
    @staticmethod
    async def get_typical_template(
        db: AsyncSession,
        category_path: str
    ) -> Optional[ItemTemplate]:
        """Получить типовой шаблон для категории (ищет в категории и родительских)"""
        # Сначала в текущей категории
        stmt = select(ItemTemplate).where(
            ItemTemplate.category_path == category_path,
            ItemTemplate.is_typical_template == True
        ).order_by(ItemTemplate.id)
        result = await db.execute(stmt)
        template = result.scalars().first()
        
        if template:
            return template
        
        # Затем в родительских
        path_parts = category_path.split("/")
        for i in range(len(path_parts) - 1, 0, -1):
            parent_path = "/".join(path_parts[:i])
            stmt = select(ItemTemplate).where(
                ItemTemplate.category_path == parent_path,
                ItemTemplate.is_typical_template == True
            ).order_by(ItemTemplate.id)
            result = await db.execute(stmt)
            template = result.scalars().first()
            if template:
                return template
        
        return None
