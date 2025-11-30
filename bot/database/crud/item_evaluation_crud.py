"""
CRUD операции для новой системы оценок на основе JSON шаблонов.

Таблицы:
  - Device: конкретные устройства
  - ItemEvaluation: готовые оценки
  - TemplateStats: статистика по шаблонам
"""

from __future__ import annotations

from typing import Optional, Sequence, List, Dict, Any
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.database import Device, ItemEvaluation, ItemTemplate, TemplateStats, User
from bot.database.item_price_calculator import ItemPriceCalculator


class DeviceCRUD:
    """CRUD операции для таблицы devices"""
    
    @staticmethod
    async def get(db: AsyncSession, device_id: int) -> Optional[Device]:
        """Получить устройство по ID"""
        return await db.get(Device, device_id)
    
    @staticmethod
    async def create(
        db: AsyncSession,
        template_id: int,
        template_object_id: str,
        category_path: str,
        title: str,
        serial_or_imei: Optional[str] = None,
        device_data: Optional[Dict[str, Any]] = None
    ) -> Device:
        """Создать новое устройство"""
        device = Device(
            template_id=template_id,
            template_object_id=template_object_id,
            category_path=category_path,
            title=title,
            serial_or_imei=serial_or_imei,
            device_data=device_data
        )
        db.add(device)
        await db.commit()
        await db.refresh(device)
        return device
    
    @staticmethod
    async def find_by_serial_or_imei(
        db: AsyncSession,
        serial_or_imei: str
    ) -> Optional[Device]:
        """Найти устройство по серийнику/IMEI"""
        stmt = select(Device).where(Device.serial_or_imei == serial_or_imei)
        result = await db.execute(stmt)
        return result.scalars().first()
    
    @staticmethod
    async def list_by_template(
        db: AsyncSession,
        template_object_id: str,
        limit: int = 100
    ) -> List[Device]:
        """Получить список устройств по шаблону"""
        stmt = (
            select(Device)
            .where(Device.template_object_id == template_object_id)
            .order_by(Device.created_at.desc())
            .limit(limit)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())


class ItemEvaluationCRUD:
    """CRUD операции для таблицы item_evaluations"""
    
    @staticmethod
    async def get(db: AsyncSession, evaluation_id: int) -> Optional[ItemEvaluation]:
        """Получить оценку по ID"""
        return await db.get(ItemEvaluation, evaluation_id)
    
    @staticmethod
    async def create(
        db: AsyncSession,
        device_id: int,
        template_id: int,
        template_object_id: str,
        evaluator_id: Optional[int],
        base_price_rub: float | Decimal,
        defect_tabs: List[Dict[str, Any]],
        notes: Optional[str] = None
    ) -> ItemEvaluation:
        """
        Создать новую оценку.
        
        Args:
            db: Сессия БД
            device_id: ID устройства
            template_id: ID шаблона
            template_object_id: UUID шаблона
            evaluator_id: ID оценщика (пользователя)
            base_price_rub: Базовая цена
            defect_tabs: Список вкладок с выбранными вариантами
            notes: Примечания
        
        Returns:
            ItemEvaluation: Созданная оценка
        """
        # Валидация defect_tabs
        is_valid, error_msg = ItemPriceCalculator.validate_defect_tabs(defect_tabs)
        if not is_valid:
            raise ValueError(f"Невалидные defect_tabs: {error_msg}")
        
        # Расчет итоговой цены
        final_price, total_percent, total_fixed, was_rejected = ItemPriceCalculator.calculate_price(
            base_price_rub,
            defect_tabs
        )
        
        # Создание записи
        evaluation = ItemEvaluation(
            device_id=device_id,
            template_id=template_id,
            template_object_id=template_object_id,
            evaluator_id=evaluator_id,
            base_price_rub=Decimal(str(base_price_rub)),
            final_price_rub=Decimal(str(final_price)),
            total_percent=Decimal(str(total_percent)),
            total_fixed=Decimal(str(total_fixed)),
            raw_result_json=defect_tabs,
            notes=notes
        )
        
        db.add(evaluation)
        await db.commit()
        await db.refresh(evaluation)
        
        # Обновление статистики
        await TemplateStatsCRUD.update_stats_after_evaluation(
            db,
            template_object_id
        )
        
        return evaluation
    
    @staticmethod
    async def list_by_template(
        db: AsyncSession,
        template_object_id: str,
        limit: int = 100
    ) -> List[ItemEvaluation]:
        """Получить список оценок по шаблону"""
        stmt = (
            select(ItemEvaluation)
            .where(ItemEvaluation.template_object_id == template_object_id)
            .order_by(ItemEvaluation.created_at.desc())
            .limit(limit)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
    
    @staticmethod
    async def list_by_evaluator(
        db: AsyncSession,
        evaluator_id: int,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        limit: int = 100
    ) -> List[ItemEvaluation]:
        """Получить список оценок по оценщику"""
        conditions = [ItemEvaluation.evaluator_id == evaluator_id]
        
        if start:
            conditions.append(ItemEvaluation.created_at >= start)
        if end:
            conditions.append(ItemEvaluation.created_at <= end)
        
        stmt = (
            select(ItemEvaluation)
            .where(and_(*conditions))
            .order_by(ItemEvaluation.created_at.desc())
            .limit(limit)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
    
    @staticmethod
    async def list_in_period(
        db: AsyncSession,
        start: datetime,
        end: datetime,
        template_object_id: Optional[str] = None,
        limit: int = 1000
    ) -> List[ItemEvaluation]:
        """Получить список оценок за период"""
        conditions = [
            ItemEvaluation.created_at >= start,
            ItemEvaluation.created_at <= end
        ]
        
        if template_object_id:
            conditions.append(ItemEvaluation.template_object_id == template_object_id)
        
        stmt = (
            select(ItemEvaluation)
            .where(and_(*conditions))
            .order_by(ItemEvaluation.created_at.desc())
            .limit(limit)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
    
    @staticmethod
    async def get_statistics_by_template(
        db: AsyncSession,
        template_object_id: str
    ) -> Dict[str, Any]:
        """Получить статистику оценок по шаблону"""
        stmt = (
            select(
                func.count(ItemEvaluation.id).label('count'),
                func.avg(ItemEvaluation.final_price_rub).label('avg_price'),
                func.min(ItemEvaluation.final_price_rub).label('min_price'),
                func.max(ItemEvaluation.final_price_rub).label('max_price'),
            )
            .where(ItemEvaluation.template_object_id == template_object_id)
        )
        result = await db.execute(stmt)
        row = result.first()
        
        if row and row.count > 0:
            return {
                'count': row.count,
                'avg_price': float(row.avg_price) if row.avg_price else None,
                'min_price': float(row.min_price) if row.min_price else None,
                'max_price': float(row.max_price) if row.max_price else None,
            }
        return {
            'count': 0,
            'avg_price': None,
            'min_price': None,
            'max_price': None,
        }
    
    @staticmethod
    async def get_recent_prices_hints(
        db: AsyncSession,
        template_object_id: str,
        category_path: str,
        limit: int = 3
    ) -> Dict[str, Any]:
        """
        Получить подсказки по последним ценам для оценщика.
        
        Сначала ищет точное совпадение по template_object_id (например, iPhone 14).
        Если нужно больше подсказок, ищет похожие по category_path (например, все iPhone).
        
        Args:
            db: Сессия БД
            template_object_id: UUID шаблона (точное устройство)
            category_path: Путь категории (например, "Техника/Телефоны/iPhone")
            limit: Максимальное количество подсказок (по умолчанию 3)
        
        Returns:
            Dict с exact_matches (точные совпадения) и similar_matches (похожие)
        """
        from loguru import logger
        
        logger.info(f"[HINTS_QUERY] Поиск подсказок: template_object_id={template_object_id}, category_path={category_path}")
        
        # Получаем точные совпадения по шаблону
        stmt_exact = (
            select(ItemEvaluation)
            .where(ItemEvaluation.template_object_id == template_object_id)
            .order_by(ItemEvaluation.created_at.desc())
            .limit(limit)
        )
        result_exact = await db.execute(stmt_exact)
        exact_evaluations = list(result_exact.scalars().all())
        
        logger.info(f"[HINTS_QUERY] Найдено точных совпадений: {len(exact_evaluations)}")
        
        exact_matches = []
        for eval in exact_evaluations:
            # Загружаем связанный шаблон для получения названия
            template = await db.get(ItemTemplate, eval.template_id)
            exact_matches.append({
                'final_price': float(eval.final_price_rub),
                'base_price': float(eval.base_price_rub),
                'date': eval.created_at,
                'title': template.title if template else "Без названия",
                'is_exact': True,
                'status': eval.status if hasattr(eval, 'status') else 'completed'
            })
        
        # Если точных совпадений меньше чем нужно, ищем похожие по категории
        similar_matches = []
        if len(exact_matches) < limit:
            remaining = limit - len(exact_matches)
            
            # Извлекаем базовую категорию из пути (например, "iPhone" из "Техника/Телефоны/iPhone")
            category_parts = category_path.split('/')
            if len(category_parts) > 0:
                base_category = category_parts[-1]  # Последняя часть пути
                
                # Ищем оценки с похожим category_path (содержит base_category)
                stmt_similar = (
                    select(ItemEvaluation)
                    .join(ItemTemplate, ItemEvaluation.template_id == ItemTemplate.id)
                    .where(
                        and_(
                            ItemTemplate.category_path.like(f"%{base_category}%"),
                            ItemEvaluation.template_object_id != template_object_id  # Исключаем уже найденные
                        )
                    )
                    .order_by(ItemEvaluation.created_at.desc())
                    .limit(remaining)
                )
                result_similar = await db.execute(stmt_similar)
                similar_evaluations = list(result_similar.scalars().all())
                
                for eval in similar_evaluations:
                    template = await db.get(ItemTemplate, eval.template_id)
                    similar_matches.append({
                        'final_price': float(eval.final_price_rub),
                        'base_price': float(eval.base_price_rub),
                        'date': eval.created_at,
                        'title': template.title if template else "Без названия",
                        'is_exact': False,
                        'status': eval.status if hasattr(eval, 'status') else 'completed'
                    })
        
        return {
            'exact_matches': exact_matches,
            'similar_matches': similar_matches,
            'total_count': len(exact_matches) + len(similar_matches)
        }
    
    @staticmethod
    async def get_defect_price_adjustments_hints(
        db: AsyncSession,
        template_object_id: str,
        category_path: str,
        defect_tabs: List[Dict[str, Any]],
        limit: int = 3
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Получить подсказки по уменьшениям цен для каждого дефекта.
        
        Для каждого дефекта ищет последние оценки с таким же дефектом:
        1. Сначала в точно таком же устройстве (template_object_id)
        2. Если недостаточно, в похожих устройствах (category_path)
        
        Args:
            db: Сессия БД
            template_object_id: UUID шаблона
            category_path: Путь категории
            defect_tabs: Список вкладок с дефектами из оценки
            limit: Количество подсказок на дефект
        
        Returns:
            Dict где ключ - это "tab_id:criterion_id", а значение - список подсказок
        """
        hints = {}
        
        # Обрабатываем каждую вкладку дефектов
        for tab in defect_tabs:
            tab_id = tab.get('tab_id')
            items = tab.get('items', [])
            
            for item in items:
                criterion_id = item.get('item_id')
                selected_option_id = item.get('selected_option_id')
                
                if not criterion_id or not selected_option_id:
                    continue
                
                defect_key = f"{tab_id}:{criterion_id}"
                
                # Ищем точные совпадения (тот же шаблон, тот же дефект)
                stmt_exact = (
                    select(ItemEvaluation)
                    .where(ItemEvaluation.template_object_id == template_object_id)
                    .order_by(ItemEvaluation.created_at.desc())
                    .limit(100)  # Берем больше, чтобы отфильтровать по дефекту
                )
                result_exact = await db.execute(stmt_exact)
                exact_evaluations = list(result_exact.scalars().all())
                
                exact_hints = []
                for eval in exact_evaluations:
                    # Проверяем raw_result_json на наличие этого дефекта
                    if eval.raw_result_json:
                        for eval_tab in eval.raw_result_json:
                            if eval_tab.get('tab_id') == tab_id:
                                eval_items = eval_tab.get('items', [])
                                for eval_item in eval_items:
                                    if (eval_item.get('item_id') == criterion_id and 
                                        eval_item.get('selected_option_id') == selected_option_id):
                                        # Нашли точное совпадение дефекта
                                        template = await db.get(ItemTemplate, eval.template_id)
                                        exact_hints.append({
                                            'base_price': float(eval.base_price_rub),
                                            'final_price': float(eval.final_price_rub),
                                            'adjustment': float(eval.base_price_rub - eval.final_price_rub),
                                            'total_percent': float(eval.total_percent),
                                            'total_fixed': float(eval.total_fixed),
                                            'date': eval.created_at,
                                            'title': template.title if template else "Без названия",
                                            'is_exact': True,
                                            'status': eval.status if hasattr(eval, 'status') else 'completed'
                                        })
                                        break
                    
                    if len(exact_hints) >= limit:
                        break
                
                # Если недостаточно точных, ищем похожие
                similar_hints = []
                if len(exact_hints) < limit:
                    remaining = limit - len(exact_hints)
                    category_parts = category_path.split('/')
                    if len(category_parts) > 0:
                        base_category = category_parts[-1]
                        
                        stmt_similar = (
                            select(ItemEvaluation)
                            .join(ItemTemplate, ItemEvaluation.template_id == ItemTemplate.id)
                            .where(
                                and_(
                                    ItemTemplate.category_path.like(f"%{base_category}%"),
                                    ItemEvaluation.template_object_id != template_object_id
                                )
                            )
                            .order_by(ItemEvaluation.created_at.desc())
                            .limit(100)
                        )
                        result_similar = await db.execute(stmt_similar)
                        similar_evaluations = list(result_similar.scalars().all())
                        
                        for eval in similar_evaluations:
                            if eval.raw_result_json:
                                for eval_tab in eval.raw_result_json:
                                    if eval_tab.get('tab_id') == tab_id:
                                        eval_items = eval_tab.get('items', [])
                                        for eval_item in eval_items:
                                            if (eval_item.get('item_id') == criterion_id and 
                                                eval_item.get('selected_option_id') == selected_option_id):
                                                template = await db.get(ItemTemplate, eval.template_id)
                                                similar_hints.append({
                                                    'base_price': float(eval.base_price_rub),
                                                    'final_price': float(eval.final_price_rub),
                                                    'adjustment': float(eval.base_price_rub - eval.final_price_rub),
                                                    'total_percent': float(eval.total_percent),
                                                    'total_fixed': float(eval.total_fixed),
                                                    'date': eval.created_at,
                                                    'title': template.title if template else "Без названия",
                                                    'is_exact': False,
                                                    'status': eval.status if hasattr(eval, 'status') else 'completed'
                                                })
                                                break
                            
                            if len(similar_hints) >= remaining:
                                break
                
                # Сохраняем подсказки для этого дефекта
                all_hints = exact_hints + similar_hints
                if all_hints:
                    hints[defect_key] = all_hints[:limit]
        
        return hints


class TemplateStatsCRUD:
    """CRUD операции для таблицы template_stats"""
    
    @staticmethod
    async def get(db: AsyncSession, template_object_id: str) -> Optional[TemplateStats]:
        """Получить статистику по шаблону"""
        stmt = select(TemplateStats).where(
            TemplateStats.template_object_id == template_object_id
        )
        result = await db.execute(stmt)
        return result.scalars().first()
    
    @staticmethod
    async def get_or_create(
        db: AsyncSession,
        template_object_id: str
    ) -> TemplateStats:
        """Получить или создать статистику"""
        stats = await TemplateStatsCRUD.get(db, template_object_id)
        if stats is None:
            stats = TemplateStats(template_object_id=template_object_id)
            db.add(stats)
            await db.commit()
            await db.refresh(stats)
        return stats
    
    @staticmethod
    async def update_stats_after_evaluation(
        db: AsyncSession,
        template_object_id: str
    ) -> TemplateStats:
        """
        Обновить статистику после новой оценки.
        
        Используется после создания новой оценки для актуализации статистики.
        """
        stats = await TemplateStatsCRUD.get_or_create(db, template_object_id)
        
        # Получаем все оценки по шаблону
        evaluations = await ItemEvaluationCRUD.list_by_template(
            db,
            template_object_id,
            limit=10000
        )
        
        if not evaluations:
            stats.count_evaluations = 0
            stats.avg_final_price_rub = None
            stats.median_final_price_rub = None
            stats.common_options_json = None
        else:
            prices = [float(eval.final_price_rub) for eval in evaluations]
            prices_sorted = sorted(prices)
            
            # Средняя цена
            stats.avg_final_price_rub = Decimal(str(sum(prices) / len(prices)))
            
            # Медианная цена
            n = len(prices_sorted)
            if n % 2 == 0:
                median = (prices_sorted[n // 2 - 1] + prices_sorted[n // 2]) / 2
            else:
                median = prices_sorted[n // 2]
            stats.median_final_price_rub = Decimal(str(median))
            
            # Количество оценок
            stats.count_evaluations = len(evaluations)
            
            # Частые варианты выбора
            item_option_counts: Dict[str, Dict[str, int]] = {}
            for eval in evaluations:
                raw_result = eval.raw_result_json
                for tab in raw_result:
                    items = tab.get("items", [])
                    for item in items:
                        item_id = item.get("item_id")
                        selected_option_id = item.get("selected_option_id")
                        if item_id and selected_option_id:
                            if item_id not in item_option_counts:
                                item_option_counts[item_id] = {}
                            if selected_option_id not in item_option_counts[item_id]:
                                item_option_counts[item_id][selected_option_id] = 0
                            item_option_counts[item_id][selected_option_id] += 1
            
            # Оставляем только самые частые варианты (топ-1 для каждого критерия)
            common_options = {}
            for item_id, option_counts in item_option_counts.items():
                if option_counts:
                    most_common = max(option_counts.items(), key=lambda x: x[1])
                    common_options[item_id] = {
                        'option_id': most_common[0],
                        'count': most_common[1]
                    }
            
            stats.common_options_json = common_options if common_options else None
        
        await db.commit()
        await db.refresh(stats)
        return stats
    
    @staticmethod
    async def update_recommended_base_price(
        db: AsyncSession,
        template_object_id: str,
        recommended_base_price_rub: float | Decimal
    ) -> TemplateStats:
        """Обновить рекомендованную базовую цену"""
        stats = await TemplateStatsCRUD.get_or_create(db, template_object_id)
        stats.recommended_base_price_rub = Decimal(str(recommended_base_price_rub))
        await db.commit()
        await db.refresh(stats)
        return stats

