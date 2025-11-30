"""Скрипт для тестирования получения подсказок"""
import asyncio
from bot.database.database import SessionLocal
from bot.database.crud.item_evaluation_crud import ItemEvaluationCRUD


async def test_hints():
    # Укажите здесь template_object_id из вашей оценки
    # Его можно получить из скрипта check_evaluations.py
    template_object_id = input("Введите template_object_id для тестирования: ").strip()
    category_path = input("Введите category_path (например, 'Техника/Телефоны/iPhone'): ").strip()
    
    print(f"\n🔍 Тестирование получения подсказок...")
    print(f"   template_object_id: {template_object_id}")
    print(f"   category_path: {category_path}")
    
    async with SessionLocal() as db:
        hints = await ItemEvaluationCRUD.get_recent_prices_hints(
            db,
            template_object_id,
            category_path,
            limit=3
        )
        
        print(f"\n📊 Результаты:")
        print(f"   Всего подсказок: {hints['total_count']}")
        print(f"   Точных совпадений: {len(hints['exact_matches'])}")
        print(f"   Похожих: {len(hints['similar_matches'])}")
        
        if hints['exact_matches']:
            print("\n✅ Точные совпадения:")
            for hint in hints['exact_matches']:
                print(f"  • {hint['title']}")
                print(f"    Цена: {hint['final_price']} руб.")
                print(f"    Дата: {hint['date']}")
                print(f"    Статус: {hint.get('status', 'completed')}")
        
        if hints['similar_matches']:
            print("\n📋 Похожие модели:")
            for hint in hints['similar_matches']:
                print(f"  • {hint['title']}")
                print(f"    Цена: {hint['final_price']} руб.")
                print(f"    Дата: {hint['date']}")
                print(f"    Статус: {hint.get('status', 'completed')}")
        
        if hints['total_count'] == 0:
            print("\n⚠️ Подсказок не найдено!")
            print("   Возможные причины:")
            print("   1. Неверный template_object_id")
            print("   2. Нет оценок с таким template_object_id")
            print("   3. Запустите check_evaluations.py чтобы увидеть доступные template_object_id")


if __name__ == "__main__":
    asyncio.run(test_hints())

