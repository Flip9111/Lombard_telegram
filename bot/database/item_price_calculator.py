"""
Модуль для расчета итоговой цены по алгоритму из документации.

Алгоритм расчета итоговой цены:

  1. Если хотя бы один вариант имеет effect.type = 'REJECT':
     → итоговая_цена = 0 (отказ в выкупе)

  2. Иначе:
     a) Суммируются все PERCENT эффекты: total_percent
     b) Суммируются все FIXED эффекты: total_fixed
     c) Применяется процентное снижение:
        цена_после_процента = базовая_цена * (1 - min(total_percent, 100) / 100)
     d) Применяется фиксированное снижение:
        итоговая_цена = max(0, floor(цена_после_процента - total_fixed))
"""

from __future__ import annotations

import math
from typing import Dict, Any, List, Optional, Tuple
from decimal import Decimal


class ItemPriceCalculator:
    """Калькулятор итоговой цены для оценки товара"""
    
    @staticmethod
    def _extract_selected_options(defect_tabs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Извлекает все выбранные варианты (options) из defect_tabs.
        
        Args:
            defect_tabs: Список вкладок оценки с выбранными вариантами
        
        Returns:
            Список словарей с данными выбранных вариантов (включая effect)
        """
        selected_options = []
        
        for tab in defect_tabs:
            items = tab.get("items", [])
            for item in items:
                selected_option_id = item.get("selected_option_id")
                if selected_option_id is None:
                    continue
                
                options = item.get("options", [])
                for option in options:
                    if option.get("option_id") == selected_option_id:
                        selected_options.append(option)
                        break
        
        return selected_options
    
    @staticmethod
    def calculate_price(
        base_price: float | Decimal,
        defect_tabs: List[Dict[str, Any]]
    ) -> Tuple[float, float, float, bool]:
        """
        Рассчитывает итоговую цену на основе базовой цены и выбранных вариантов.
        
        Args:
            base_price: Базовая цена товара в рублях
            defect_tabs: Список вкладок оценки с выбранными вариантами
        
        Returns:
            Tuple[float, float, float, bool]: 
                (итоговая_цена, total_percent, total_fixed, был_отказ)
        
        Пример:
            Базовая цена: 10 000 руб
            Экран (легкие царапины): -5% (PERCENT)
            Батарея (износ 20-30%): -5% (PERCENT)
            Корпус (царапины): -500 руб (FIXED)
            
            Результат:
                итоговая_цена = 8500 руб
                total_percent = 10.0
                total_fixed = 500.0
                был_отказ = False
        """
        # Конвертируем в Decimal для точных вычислений
        base_price_decimal = Decimal(str(base_price))
        
        # Извлекаем выбранные варианты
        selected_options = ItemPriceCalculator._extract_selected_options(defect_tabs)
        
        # Проверяем на отказ (REJECT)
        for option in selected_options:
            effect = option.get("effect", {})
            if effect.get("type") == "REJECT":
                return (0.0, 0.0, 0.0, True)
        
        # Суммируем эффекты
        total_percent = Decimal(0)
        total_fixed = Decimal(0)
        
        for option in selected_options:
            effect = option.get("effect", {})
            effect_type = effect.get("type")
            effect_value = effect.get("value", 0)
            
            if effect_type == "PERCENT":
                total_percent += Decimal(str(effect_value))
            elif effect_type == "FIXED":
                total_fixed += Decimal(str(effect_value))
            # NONE и REJECT уже обработаны
        
        # Ограничиваем процент максимумом 100%
        total_percent = min(total_percent, Decimal(100))
        
        # Применяем процентное снижение
        price_after_percent = base_price_decimal * (Decimal(1) - total_percent / Decimal(100))
        
        # Применяем фиксированное снижение
        final_price_decimal = max(Decimal(0), (price_after_percent - total_fixed).quantize(Decimal('1'), rounding=math.floor))
        
        return (
            float(final_price_decimal),
            float(total_percent),
            float(total_fixed),
            False
        )
    
    @staticmethod
    def validate_defect_tabs(defect_tabs: List[Dict[str, Any]]) -> Tuple[bool, Optional[str]]:
        """
        Валидирует структуру defect_tabs.
        
        Args:
            defect_tabs: Список вкладок оценки
        
        Returns:
            Tuple[bool, Optional[str]]: (валидно, сообщение_об_ошибке)
        """
        if not isinstance(defect_tabs, list):
            return False, "defect_tabs должен быть списком"
        
        for tab_idx, tab in enumerate(defect_tabs):
            if not isinstance(tab, dict):
                return False, f"Вкладка {tab_idx} должна быть словарем"
            
            items = tab.get("items", [])
            if not isinstance(items, list):
                return False, f"Вкладка {tab_idx}: items должен быть списком"
            
            for item_idx, item in enumerate(items):
                if not isinstance(item, dict):
                    return False, f"Вкладка {tab_idx}, критерий {item_idx}: должен быть словарем"
                
                # Проверяем наличие options
                options = item.get("options", [])
                if not isinstance(options, list):
                    return False, f"Вкладка {tab_idx}, критерий {item_idx}: options должен быть списком"
                
                # Проверяем выбранный вариант (если есть)
                selected_option_id = item.get("selected_option_id")
                if selected_option_id is not None:
                    # Проверяем, что выбранный вариант существует в options
                    option_ids = [opt.get("option_id") for opt in options]
                    if selected_option_id not in option_ids:
                        return False, (
                            f"Вкладка {tab_idx}, критерий {item_idx}: "
                            f"выбранный вариант {selected_option_id} не найден в options"
                        )
        
        return True, None

