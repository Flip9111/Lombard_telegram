#!/usr/bin/env python3
"""
Скрипт для проверки пользователя и шаблонов в БД.

Использование:
    python scripts/check_user_and_templates.py <telegram_id>
"""

import sys
import asyncio
import io
from pathlib import Path

# Исправление кодировки для Windows
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# Добавляем корневую директорию в путь
sys.path.insert(0, str(Path(__file__).parent.parent))

from bot.database.database import SessionLocal, Category, ItemTemplate
from bot.database.crud.user_crud import UserCRUD
from bot.database.item_template_loader import ItemTemplateLoader
from sqlalchemy import select, func


async def check_user(tg_id: int):
    """Проверить пользователя"""
    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, tg_id)
        if user:
            print(f"✅ Пользователь найден:")
            print(f"   ID: {user.u_id}")
            print(f"   Telegram ID: {user.t_id}")
            print(f"   Имя: {user.first_name} {user.last_name or ''}")
            print(f"   Роль: {user.role}")
            print(f"   В бане: {user.in_ban}")
            print(f"   Оператор: {user.role in {'operator', 'admin'}}")
        else:
            print(f"❌ Пользователь с Telegram ID {tg_id} не найден в БД")
            return False
    return True


async def check_categories():
    """Проверить категории"""
    async with SessionLocal() as session:
        stmt = select(func.count(Category.id))
        result = await session.execute(stmt)
        count = result.scalar_one() or 0
        
        print(f"\n📁 Категории в БД: {count}")
        
        if count > 0:
            stmt = select(Category).order_by(Category.parent_id, Category.name).limit(20)
            result = await session.execute(stmt)
            categories = result.scalars().all()
            
            print(f"   Первые 20 категорий:")
            for cat in categories:
                parent_info = f" (родитель: {cat.parent_id})" if cat.parent_id else " (корневая)"
                print(f"   - {cat.name} (ID: {cat.id}){parent_info}")
        else:
            print("   ⚠️ Категории отсутствуют! Нужно импортировать шаблоны.")


async def check_templates():
    """Проверить шаблоны"""
    async with SessionLocal() as session:
        stmt = select(func.count(ItemTemplate.id))
        result = await session.execute(stmt)
        count = result.scalar_one() or 0
        
        print(f"\n📦 Шаблоны в БД: {count}")
        
        if count > 0:
            # Показываем уникальные пути категорий
            stmt = select(ItemTemplate.category_path).distinct().limit(20)
            result = await session.execute(stmt)
            category_paths = [row[0] for row in result.all() if row[0]]
            
            print(f"   Уникальные пути категорий (первые 20):")
            for path in category_paths:
                stmt = select(func.count(ItemTemplate.id)).where(ItemTemplate.category_path == path)
                result = await session.execute(stmt)
                template_count = result.scalar_one() or 0
                print(f"   - {path} ({template_count} шаблонов)")
        else:
            print("   ⚠️ Шаблоны отсутствуют! Нужно импортировать ZIP архив.")


async def main():
    if len(sys.argv) < 2:
        print("Использование:")
        print(f"  python {sys.argv[0]} <telegram_id>")
        print()
        print("Пример:")
        print(f"  python {sys.argv[0]} 616538366")
        sys.exit(1)
    
    try:
        tg_id = int(sys.argv[1])
    except ValueError:
        print(f"❌ Ошибка: '{sys.argv[1]}' не является числом")
        sys.exit(1)
    
    print(f"🔍 Проверка пользователя и шаблонов для Telegram ID: {tg_id}\n")
    
    user_exists = await check_user(tg_id)
    await check_categories()
    await check_templates()
    
    if not user_exists:
        print("\n💡 Совет: Пользователь должен сначала отправить /start боту")
    else:
        print("\n💡 Совет: Если пользователь не оператор, установите роль:")
        print(f"   /set_role {tg_id} operator")


if __name__ == "__main__":
    asyncio.run(main())

