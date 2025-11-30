"""Быстрая проверка данных в БД"""
import asyncio
from sqlalchemy import select, func, text
from bot.database.database import SessionLocal, ItemEvaluation, ItemTemplate


async def check_db():
    async with SessionLocal() as db:
        print("\n" + "="*60)
        print("📊 ПРОВЕРКА БАЗЫ ДАННЫХ")
        print("="*60)
        
        # 1. Проверяем item_evaluations
        result = await db.execute(select(func.count(ItemEvaluation.id)))
        eval_count = result.scalar()
        print(f"\n✅ Всего оценок в item_evaluations: {eval_count}")
        
        if eval_count == 0:
            print("\n⚠️  В таблице item_evaluations пусто!")
            print("   Оценки еще не сохранялись или используется старая таблица 'evaluations'")
            
            # Проверим старую таблицу
            try:
                result = await db.execute(text("SELECT COUNT(*) FROM evaluations"))
                old_eval_count = result.scalar()
                print(f"\n📋 Старая таблица 'evaluations': {old_eval_count} записей")
            except Exception:
                print("\n   Старая таблица 'evaluations' не найдена или пуста")
        else:
            # Показываем по шаблонам
            print("\n📊 Оценки по шаблонам:\n")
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
                count = row[1]
                
                # Получаем название
                template_result = await db.execute(
                    select(ItemTemplate.title, ItemTemplate.category_path)
                    .where(ItemTemplate.object_id == template_id)
                )
                template_row = template_result.first()
                
                if template_row:
                    title = template_row[0]
                    category = template_row[1]
                    print(f"  📱 {title}")
                    print(f"     Категория: {category}")
                    print(f"     template_object_id: {template_id}")
                    print(f"     ✅ Оценок: {count}\n")
                else:
                    print(f"  ❓ Неизвестный шаблон")
                    print(f"     template_object_id: {template_id}")
                    print(f"     ✅ Оценок: {count}\n")
            
            # Проверяем статусы (если поле есть)
            try:
                result3 = await db.execute(
                    select(
                        ItemEvaluation.status,
                        func.count(ItemEvaluation.id).label('count')
                    )
                    .group_by(ItemEvaluation.status)
                )
                
                print("📈 Статистика по статусам:\n")
                for row in result3:
                    status = row[0]
                    count = row[1]
                    icon = "✅" if status == "completed" else "❌"
                    print(f"  {icon} {status}: {count}")
            except Exception:
                print("   (поле status еще не добавлено - нужно применить миграцию)")
            
            # Последние 5 оценок
            print("\n\n📝 Последние 5 оценок:\n")
            result4 = await db.execute(
                select(ItemEvaluation)
                .order_by(ItemEvaluation.created_at.desc())
                .limit(5)
            )
            evaluations = result4.scalars().all()
            
            for i, eval in enumerate(evaluations, 1):
                template_result = await db.execute(
                    select(ItemTemplate.title)
                    .where(ItemTemplate.object_id == eval.template_object_id)
                )
                template_name = template_result.scalar()
                
                print(f"  {i}. {template_name or 'Неизвестный товар'}")
                print(f"     ID: {eval.id}")
                print(f"     Базовая цена: {eval.base_price_rub} ₽")
                print(f"     Финальная цена: {eval.final_price_rub} ₽")
                status_text = f" ({eval.status})" if hasattr(eval, 'status') else ""
                print(f"     Дата: {eval.created_at}{status_text}\n")
        
        # Проверяем шаблоны
        result5 = await db.execute(select(func.count(ItemTemplate.id)))
        template_count = result5.scalar()
        print(f"\n📋 Всего шаблонов в item_templates: {template_count}")
        
        print("\n" + "="*60)
        print("✅ ПРОВЕРКА ЗАВЕРШЕНА")
        print("="*60 + "\n")


if __name__ == "__main__":
    asyncio.run(check_db())

