#!/usr/bin/env python3
"""
Скрипт для подготовки ZIP архива с шаблонами из JSON файлов.

Использование:
    python scripts/prepare_template_archive.py input_dir output.zip
    
    input_dir - директория с JSON файлами (структура categories/.../*.item.json)
    output.zip - имя выходного ZIP архива
"""

import sys
import zipfile
from pathlib import Path
from typing import List


def find_item_json_files(root_dir: Path) -> List[Path]:
    """Находит все файлы *.item.json в директории"""
    item_files = list(root_dir.rglob("*.item.json"))
    return item_files


def create_archive(input_dir: Path, output_zip: Path) -> tuple[int, List[str]]:
    """
    Создает ZIP архив из директории с шаблонами.
    
    Args:
        input_dir: Директория с папкой categories/
        output_zip: Путь к выходному ZIP файлу
        
    Returns:
        Tuple[int, List[str]]: (количество файлов, список ошибок)
    """
    input_dir = Path(input_dir).resolve()
    output_zip = Path(output_zip).resolve()
    
    # Проверяем наличие папки categories
    categories_dir = input_dir / "categories"
    if not categories_dir.exists():
        return 0, [f"Папка 'categories' не найдена в {input_dir}"]
    
    # Находим все файлы шаблонов
    item_files = find_item_json_files(categories_dir)
    if not item_files:
        return 0, [f"Не найдено файлов *.item.json в {categories_dir}"]
    
    errors = []
    added_count = 0
    
    # Создаем ZIP архив
    with zipfile.ZipFile(output_zip, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for item_file in item_files:
            try:
                # Получаем относительный путь от categories/
                # Например: categories/Техника/Телефоны/143.item.json -> Техника/Телефоны/143.item.json
                relative_path = item_file.relative_to(categories_dir)
                # Добавляем префикс categories/ для структуры архива
                archive_path = f"categories/{relative_path.as_posix()}"
                
                zipf.write(item_file, archive_path)
                added_count += 1
                print(f"✓ Добавлен: {archive_path}")
            except Exception as e:
                error_msg = f"Ошибка при добавлении {item_file}: {e}"
                errors.append(error_msg)
                print(f"✗ {error_msg}")
    
    return added_count, errors


def main():
    """Главная функция"""
    if len(sys.argv) < 3:
        print("Использование:")
        print(f"  python {sys.argv[0]} <input_dir> <output.zip>")
        print()
        print("Пример:")
        print(f"  python {sys.argv[0]} ./templates ./templates_archive.zip")
        print()
        print("Структура input_dir должна быть:")
        print("  input_dir/")
        print("    categories/")
        print("      [категории]/")
        print("        *.item.json")
        sys.exit(1)
    
    input_dir = Path(sys.argv[1])
    output_zip = Path(sys.argv[2])
    
    if not input_dir.exists():
        print(f"❌ Ошибка: Директория '{input_dir}' не существует")
        sys.exit(1)
    
    if not input_dir.is_dir():
        print(f"❌ Ошибка: '{input_dir}' не является директорией")
        sys.exit(1)
    
    print(f"📦 Создание архива из '{input_dir}'...")
    print(f"📁 Выходной файл: {output_zip}")
    print()
    
    added_count, errors = create_archive(input_dir, output_zip)
    
    print()
    if errors:
        print(f"⚠️  Обработано файлов: {added_count}")
        print(f"❌ Ошибок: {len(errors)}")
        for error in errors:
            print(f"   - {error}")
    else:
        print(f"✅ Успешно создан архив: {output_zip}")
        print(f"📥 Добавлено файлов: {added_count}")
        print(f"📊 Размер архива: {output_zip.stat().st_size / 1024 / 1024:.2f} МБ")


if __name__ == "__main__":
    main()

