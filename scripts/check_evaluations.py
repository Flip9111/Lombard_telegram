"""Скрипт для проверки данных в таблице item_evaluations"""
import asyncio
from sqlalchemy import select, func
from bot.database.database import SessionLocal, ItemEvaluation, ItemTemplate


async def check_evaluations():
    async with SessionLocal() as db:
        # Проверяем общее количество оценок
        result = await db.execute(select(func.count(ItemEvaluation.id)))
        count = result.scalar()
        print(f"\n✅ Всего оценок в item_evaluations: {count}")
        
        if count == 0:
            print("\n⚠️ ПРОБЛЕМА: В таблице item_evaluations нет записей!")
            print("   Оценки, возможно, сохраняются в старую таблицу 'evaluations'")
            print("   Нужно сохранять оценки в новую таблицу item_evaluations")
            return
        
        # Показываем по каким шаблонам есть оценки
        print("\n📊 Оценки по шаблонам:")
        result2 = await db.execute(
            select(
                ItemEvaluation.template_object_id,
                func.count(ItemEvaluation.id).label('count')
            )
            .group_by(ItemEvaluation.template_object_id)
            .order_by(func.count(ItemEvaluation.id).desc())
        )
        
        for row in result2:
            template_id = row[0]
            eval_count = row[1]
            
            # Получаем название шаблона
            template_result = await db.execute(
                select(ItemTemplate.title)
                .where(ItemTemplate.object_id == template_id)
            )
            template_name = template_result.scalar()
            
            print(f"  • {template_name or 'Неизвестный шаблон'}")
            print(f"    template_object_id: {template_id}")
            print(f"    Количество оценок: {eval_count}")
        
        # Показываем последние 5 оценок
        print("\n📝 Последние 5 оценок:")
        result3 = await db.execute(
            select(ItemEvaluation)
            .order_by(ItemEvaluation.created_at.desc())
            .limit(5)
        )
        evaluations = result3.scalars().all()
        
        for eval in evaluations:
            template_result = await db.execute(
                select(ItemTemplate.title)
                .where(ItemTemplate.object_id == eval.template_object_id)
            )
            template_name = template_result.scalar()
            
            print(f"\n  ID: {eval.id}")
            print(f"  Шаблон: {template_name or 'Неизвестный'}")
            print(f"  template_object_id: {eval.template_object_id}")
            print(f"  Базовая цена: {eval.base_price_rub}")
            print(f"  Финальная цена: {eval.final_price_rub}")
            print(f"  Статус: {eval.status if hasattr(eval, 'status') else 'completed'}")
            print(f"  Дата: {eval.created_at}")


if __name__ == "__main__":
    asyncio.run(check_evaluations())

