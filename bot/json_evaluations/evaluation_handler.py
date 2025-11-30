"""
Модуль для работы с JSON файлами оценок.

Тип 2: Оценка техники (*.evaluation.json) - создается в боте
Тип 3: Финальная оценка (*.final.json) - приходит извне для проверки оценщиком
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

from loguru import logger


class EvaluationHandler:
    """Обработчик JSON файлов оценок"""
    
    # Пути к папкам с оценками
    EVALUATIONS_DIR = Path("templates/evaluations")
    FINAL_DIR = Path("templates/final")
    
    @staticmethod
    def set_base_path(base_path: Path):
        """Установить базовый путь к папке templates"""
        EvaluationHandler.EVALUATIONS_DIR = base_path / "evaluations"
        EvaluationHandler.FINAL_DIR = base_path / "final"
    
    @staticmethod
    def _load_json_file(file_path: Path) -> Optional[Dict[str, Any]]:
        """Загрузить JSON файл"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            logger.error(f"[EVALUATION] Ошибка загрузки JSON файла {file_path}: {e}")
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
            logger.error(f"[EVALUATION] Ошибка сохранения JSON файла {file_path}: {e}")
            return False
    
    # ==================== ТИП 2: Оценка техники ====================
    
    @staticmethod
    def create_evaluation_json(
        template_object_id: str,
        template_title: str,
        category_path: str,
        model: Optional[str] = None,
        serial_number: Optional[str] = None,
        defect_tabs: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Создать JSON файл оценки техники (тип 2).
        
        Args:
            template_object_id: UUID шаблона
            template_title: Название шаблона
            category_path: Путь категории
            model: Модель техники
            serial_number: Серийный номер/IMEI
            defect_tabs: Массив вкладок с помеченными неисправностями
        
        Returns:
            Словарь с данными оценки
        """
        evaluation_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        
        evaluation_data = {
            "type": "evaluation",  # Тип 2
            "schema_version": "2.0",
            "evaluation_id": evaluation_id,
            "created_at": now,
            "template": {
                "object_id": template_object_id,
                "title": template_title,
                "category_path": category_path
            },
            "device": {
                "model": model,
                "serial_number": serial_number
            },
            "defect_tabs": defect_tabs or [],  # Помеченные варианты неисправностей
            "evaluator_data": {  # Заполняется оценщиком
                "price_adjustments": [],  # Снижения цены за неисправности
                "final_price_rub": None,  # Финальная цена
                "notes": None,  # Комментарий
                "evaluator_id": None,
                "evaluated_at": None
            }
        }
        
        return evaluation_data
    
    @staticmethod
    def save_evaluation(evaluation_data: Dict[str, Any]) -> Optional[Path]:
        """
        Сохранить JSON файл оценки (тип 2).
        
        Returns:
            Путь к сохраненному файлу или None
        """
        evaluation_id = evaluation_data.get("evaluation_id")
        if not evaluation_id:
            logger.error("[EVALUATION] evaluation_id отсутствует в данных")
            return None
        
        # Создаем имя файла: evaluation_<uuid>.json
        filename = f"evaluation_{evaluation_id}.json"
        file_path = EvaluationHandler.EVALUATIONS_DIR / filename
        
        if EvaluationHandler._save_json_file(file_path, evaluation_data):
            logger.info(f"[EVALUATION] Оценка сохранена: {file_path}")
            return file_path
        
        return None
    
    @staticmethod
    def load_evaluation(evaluation_id: str) -> Optional[Dict[str, Any]]:
        """Загрузить оценку по ID"""
        filename = f"evaluation_{evaluation_id}.json"
        file_path = EvaluationHandler.EVALUATIONS_DIR / filename
        
        if not file_path.exists():
            return None
        
        return EvaluationHandler._load_json_file(file_path)
    
    @staticmethod
    def update_evaluation(
        evaluation_id: str,
        price_adjustments: Optional[List[Dict[str, Any]]] = None,
        final_price_rub: Optional[float] = None,
        notes: Optional[str] = None,
        evaluator_id: Optional[int] = None
    ) -> bool:
        """
        Обновить оценку после заполнения оценщиком.
        
        Args:
            evaluation_id: ID оценки
            price_adjustments: Список снижений цены
            final_price_rub: Финальная цена
            notes: Комментарий
            evaluator_id: ID оценщика
        """
        evaluation_data = EvaluationHandler.load_evaluation(evaluation_id)
        if not evaluation_data:
            logger.error(f"[EVALUATION] Оценка {evaluation_id} не найдена")
            return False
        
        evaluator_data = evaluation_data.get("evaluator_data", {})
        
        if price_adjustments is not None:
            evaluator_data["price_adjustments"] = price_adjustments
        if final_price_rub is not None:
            evaluator_data["final_price_rub"] = final_price_rub
        if notes is not None:
            evaluator_data["notes"] = notes
        if evaluator_id is not None:
            evaluator_data["evaluator_id"] = evaluator_id
        
        evaluator_data["evaluated_at"] = datetime.now().isoformat()
        evaluation_data["evaluator_data"] = evaluator_data
        
        filename = f"evaluation_{evaluation_id}.json"
        file_path = EvaluationHandler.EVALUATIONS_DIR / filename
        
        return EvaluationHandler._save_json_file(file_path, evaluation_data)
    
    # ==================== ТИП 3: Финальная оценка ====================
    
    @staticmethod
    def load_final_evaluation(file_path: Path) -> Optional[Dict[str, Any]]:
        """Загрузить финальную оценку (тип 3) из файла"""
        data = EvaluationHandler._load_json_file(file_path)
        if data and data.get("type") == "final":
            return data
        return None
    
    @staticmethod
    def process_final_evaluation(final_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Обработать финальную оценку (тип 3) и подготовить для оценщика.
        
        Args:
            final_data: Данные финальной оценки из JSON файла
        
        Returns:
            Словарь с подготовленными данными для отправки оценщику
        """
        # Извлекаем информацию о похожих оценках
        similar_evaluations = final_data.get("similar_evaluations", [])
        suggested_price = final_data.get("suggested_price_rub")
        suggested_adjustments = final_data.get("suggested_adjustments", [])
        
        # Формируем подсказку для оценщика
        hint_data = {
            "type": "final_evaluation_hint",
            "evaluation_id": final_data.get("evaluation_id"),
            "suggested_price_rub": suggested_price,
            "suggested_adjustments": suggested_adjustments,
            "similar_cases": [
                {
                    "evaluation_id": sim.get("evaluation_id"),
                    "date": sim.get("date"),
                    "final_price": sim.get("final_price_rub"),
                    "similarity_score": sim.get("similarity_score")
                }
                for sim in similar_evaluations
            ],
            "is_combined_case": final_data.get("is_combined_case", False),
            "notes": final_data.get("notes")
        }
        
        return hint_data
    
    @staticmethod
    def save_final_evaluation(final_data: Dict[str, Any]) -> Optional[Path]:
        """Сохранить полученную финальную оценку (тип 3)"""
        evaluation_id = final_data.get("evaluation_id")
        if not evaluation_id:
            logger.error("[EVALUATION] evaluation_id отсутствует в финальной оценке")
            return None
        
        filename = f"final_{evaluation_id}.json"
        file_path = EvaluationHandler.FINAL_DIR / filename
        
        if EvaluationHandler._save_json_file(file_path, final_data):
            logger.info(f"[EVALUATION] Финальная оценка сохранена: {file_path}")
            return file_path
        
        return None


