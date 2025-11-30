"""
Модуль для работы с JSON шаблонами напрямую из файловой системы.

Типы JSON файлов:
1. Базовый шаблон (*.item.json) - начальный шаблон без цен, с флагом is_typical_template
2. Оценка техники (*.evaluation.json) - создается в боте, содержит помеченные неисправности
3. Финальная оценка (*.final.json) - формируется отдельной программой, содержит предварительную оценку
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, Dict, Any, List

from loguru import logger


class TemplateLoader:
    """Загрузчик JSON шаблонов из файловой системы"""
    
    # Путь к папке с шаблонами (будет настраиваться)
    BASE_TEMPLATES_DIR = Path("templates/categories")
    BASE_EVALUATIONS_DIR = Path("templates/evaluations")
    BASE_FINAL_DIR = Path("templates/final")
    
    @staticmethod
    def set_base_path(base_path: Path):
        """Установить базовый путь к папке templates"""
        TemplateLoader.BASE_TEMPLATES_DIR = base_path / "categories"
        TemplateLoader.BASE_EVALUATIONS_DIR = base_path / "evaluations"
        TemplateLoader.BASE_FINAL_DIR = base_path / "final"
    
    @staticmethod
    def _load_json_file(file_path: Path) -> Optional[Dict[str, Any]]:
        """Загрузить JSON файл"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            logger.error(f"[TEMPLATE] Ошибка загрузки JSON файла {file_path}: {e}")
            return None
    
    @staticmethod
    def _save_json_file(file_path: Path, data: Dict[str, Any]) -> bool:
        """Сохранить JSON файл"""
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except IOError as e:
            logger.error(f"[TEMPLATE] Ошибка сохранения JSON файла {file_path}: {e}")
            return False
    
    @staticmethod
    def _category_path_to_dir(category_path: str) -> Path:
        """Преобразовать путь категории в путь к папке"""
        parts = [p.strip() for p in category_path.split("/") if p.strip()]
        return TemplateLoader.BASE_TEMPLATES_DIR / Path(*parts)
    
    @staticmethod
    def list_templates_by_category(category_path: str, include_typical: bool = False) -> List[Dict[str, Any]]:
        """
        Получить список шаблонов для категории.
        
        Args:
            category_path: Путь категории (например: "Техника/Телефоны/iPhone")
            include_typical: Включать ли типовые шаблоны
        
        Returns:
            Список JSON объектов шаблонов
        """
        if not category_path:
            return []
        
        category_dir = TemplateLoader._category_path_to_dir(category_path)
        if not category_dir.exists():
            logger.debug(f"[TEMPLATE] Папка категории не найдена: {category_dir}")
            return []
        
        templates = []
        for item_file in category_dir.glob("*.item.json"):
            template_data = TemplateLoader._load_json_file(item_file)
            if not template_data:
                continue
            
            # Проверяем флаг типового шаблона
            is_typical = template_data.get("is_typical_template", False)
            if is_typical and not include_typical:
                continue
            
            templates.append(template_data)
        
        logger.info(f"[TEMPLATE] Найдено шаблонов для категории '{category_path}': {len(templates)}")
        return templates
    
    @staticmethod
    def get_template_by_object_id(category_path: str, object_id: str) -> Optional[Dict[str, Any]]:
        """Получить шаблон по object_id в категории"""
        category_dir = TemplateLoader._category_path_to_dir(category_path)
        if not category_dir.exists():
            return None
        
        for item_file in category_dir.glob("*.item.json"):
            template_data = TemplateLoader._load_json_file(item_file)
            if template_data and template_data.get("object_id") == object_id:
                return template_data
        
        return None
    
    @staticmethod
    def get_typical_template(category_path: str) -> Optional[Dict[str, Any]]:
        """Получить типовой шаблон для категории"""
        if not category_path:
            return None
        
        # Ищем в текущей категории
        category_dir = TemplateLoader._category_path_to_dir(category_path)
        if category_dir.exists():
            for item_file in category_dir.glob("*.item.json"):
                template_data = TemplateLoader._load_json_file(item_file)
                if template_data and template_data.get("is_typical_template", False):
                    logger.info(f"[TEMPLATE] Найден типовой шаблон в категории '{category_path}'")
                    return template_data
        
        # Ищем в родительских категориях
        path_parts = category_path.split("/")
        for i in range(len(path_parts) - 1, 0, -1):
            parent_path = "/".join(path_parts[:i])
            parent_dir = TemplateLoader._category_path_to_dir(parent_path)
            if parent_dir.exists():
                for item_file in parent_dir.glob("*.item.json"):
                    template_data = TemplateLoader._load_json_file(item_file)
                    if template_data and template_data.get("is_typical_template", False):
                        logger.info(f"[TEMPLATE] Найден типовой шаблон в родительской категории '{parent_path}'")
                        return template_data
        
        return None
    
    @staticmethod
    def is_typical_template(template_data: Dict[str, Any]) -> bool:
        """Проверить, является ли шаблон типовым"""
        return template_data.get("is_typical_template", False)
    
    @staticmethod
    def has_base_price(template_data: Dict[str, Any]) -> bool:
        """Проверить, есть ли базовая цена в шаблоне"""
        basic_info = template_data.get("basic_info", {})
        return "base_price_rub" in basic_info and basic_info["base_price_rub"] is not None


