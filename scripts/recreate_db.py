"""
Скрипт для пересоздания базы данных.

ВНИМАНИЕ: Это удалит ВСЕ данные из БД и создаст все таблицы заново!
"""

import asyncio
import sys
import io

# Исправление кодировки для Windows
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from bot.database.database import Base, engine


async def recreate_db():
    """Пересоздает всю БД"""
    print("⚠️  ВНИМАНИЕ: Все данные будут удалены!")
    print("Пересоздание БД...")
    
    async with engine.begin() as conn:
        print("Удаление всех таблиц...")
        await conn.run_sync(Base.metadata.drop_all)
        print("✅ Таблицы удалены")
        
        print("Создание новых таблиц...")
        await conn.run_sync(Base.metadata.create_all)
        print("✅ Таблицы созданы")
    
    print("\n✅ БД успешно пересоздана!")
    print("\nСозданные таблицы:")
    print("  - users")
    print("  - dialogue")
    print("  - shortcuts")
    print("  - files")
    print("  - bonuses")
    print("  - user_bonuses")
    print("  - evaluation_sessions")
    print("  - evaluation_messages")
    print("  - categories")
    print("  - brands")
    print("  - attribute_types")
    print("  - model_attribute_templates")
    print("  - model_attribute_template_items")
    print("  - models")
    print("  - defect_types")
    print("  - severity_levels")
    print("  - adjustment_rules")
    print("  - evaluations")
    print("  - change_logs")
    print("  - item_templates (НОВАЯ)")
    print("  - devices (НОВАЯ)")
    print("  - item_evaluations (НОВАЯ)")
    print("  - template_stats (НОВАЯ)")


if __name__ == "__main__":
    try:
        asyncio.run(recreate_db())
    except KeyboardInterrupt:
        print("\n❌ Операция отменена пользователем")
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()

