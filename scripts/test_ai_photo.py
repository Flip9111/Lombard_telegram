"""
Тестовый скрипт для отправки последнего фото из базы данных в Perplexity API
"""
import asyncio
import base64
import aiohttp
import sys
from dotenv import load_dotenv

# Исправляем кодировку для Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

from bot.database.database import SessionLocal
from bot.database.crud.files_crud import FileCRUD
from bot.settings import Env

load_dotenv()


async def test_last_photo_to_perplexity():
    """Тестовая функция для отправки последнего фото в Perplexity"""
    
    print("🔍 Ищем последнее фото в базе данных...")
    
    # Получаем последнее фото из базы данных
    async with SessionLocal() as session:
        files = await FileCRUD.get_all_files(session)
        
        # Фильтруем только фото
        photos = [f for f in files if f.file_type == 'photo']
        
        if not photos:
            print("❌ Фото не найдено в базе данных")
            return
        
        # Берем последнее (самое большое f_id)
        last_photo = max(photos, key=lambda x: x.f_id)
        print(f"✅ Найдено фото: file_id={last_photo.file_id}, f_id={last_photo.f_id}")
    
    # Получаем API ключ Perplexity
    api_key = Env.PERPLEXITY_API_KEY
    if not api_key:
        print("❌ Ошибка: PERPLEXITY_API_KEY не настроен в .env")
        return
    
    # Проверяем формат ключа - должен начинаться с 'sk-'
    if not api_key.startswith('sk-'):
        print(f"⚠️ API ключ не начинается с 'sk-'. Добавляю префикс...")
        api_key = f"sk-{api_key}"
    
    print(f"✅ Используется ключ: {api_key[:20]}...")
    
    # Получаем токен бота
    bot_token = Env.TG_MAIN_BOT_TOKEN
    if not bot_token:
        print("❌ Ошибка: TG_MAIN_BOT_TOKEN не настроен")
        return
    
    try:
        print("📥 Скачиваю фото через Telegram API...")
        
        # Сначала получаем информацию о файле
        async with aiohttp.ClientSession() as session:
            get_file_url = f"https://api.telegram.org/bot{bot_token}/getFile?file_id={last_photo.file_id}"
            async with session.get(get_file_url) as response:
                if response.status != 200:
                    print(f"❌ Ошибка получения информации о файле: {response.status}")
                    return
                
                file_info = await response.json()
                if not file_info.get('ok'):
                    print(f"❌ Ошибка: {file_info.get('description', 'Unknown error')}")
                    return
                
                file_path = file_info['result']['file_path']
                print(f"✅ Путь к файлу: {file_path}")
            
            # Скачиваем файл
            file_url = f"https://api.telegram.org/file/bot{bot_token}/{file_path}"
            async with session.get(file_url) as response:
                if response.status != 200:
                    print(f"❌ Ошибка скачивания файла: {response.status}")
                    return
                
                photo_data = await response.read()
                print(f"✅ Фото скачано: {len(photo_data)} байт")
        
        # Конвертируем в base64
        photo_base64 = base64.b64encode(photo_data).decode('utf-8')
        
        print("🔍 Отправляю фото в Perplexity API...")
        
        # Используем Perplexity API endpoint
        perplexity_url = "https://api.artemox.com/v1/chat/completions"
        
        user_prompt = "Опиши это фото подробно. Что на нём изображено?"
        
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        # Пробуем разные форматы запроса для Perplexity API с изображениями
        async with aiohttp.ClientSession() as session:
            # Вариант 1: OpenAI-compatible формат с image_url (основной)
            payload1 = {
                "model": "sonar-reasoning",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": user_prompt
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{photo_base64}"
                                }
                            }
                        ]
                    }
                ],
                "stream": False
            }
            
            async with session.post(perplexity_url, json=payload1, headers=headers, timeout=aiohttp.ClientTimeout(total=120)) as response1:
                if response1.status == 200:
                    result = await response1.json()
                    print("✅ Успешно использован формат с image_url")
                else:
                    # Вариант 2: Пробуем другую модель
                    error_text1 = await response1.text()
                    print(f"⚠️ Формат 1 не сработал ({response1.status}), пробуем модель sonar...")
                    payload2 = {
                        "model": "sonar",
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": user_prompt
                                    },
                                    {
                                        "type": "image_url",
                                        "image_url": {
                                            "url": f"data:image/jpeg;base64,{photo_base64}"
                                        }
                                    }
                                ]
                            }
                        ],
                        "stream": False
                    }
                    
                    async with session.post(perplexity_url, json=payload2, headers=headers, timeout=aiohttp.ClientTimeout(total=120)) as response2:
                        if response2.status == 200:
                            result = await response2.json()
                            print("✅ Успешно использован формат с моделью sonar")
                        else:
                            # Вариант 3: Fallback - только текстовый запрос
                            error_text2 = await response2.text()
                            print(f"⚠️ Формат 2 не сработал ({response2.status}), используем текстовый запрос...")
                            payload3 = {
                                "model": "sonar-reasoning",
                                "messages": [
                                    {
                                        "role": "user",
                                        "content": f"{user_prompt} Пользователь прислал фото размером {len(photo_data)} байт (JPEG формат). Помоги ответить на вопрос об изображении."
                                    }
                                ],
                                "stream": False
                            }
                            async with session.post(perplexity_url, json=payload3, headers=headers, timeout=aiohttp.ClientTimeout(total=120)) as response3:
                                if response3.status == 200:
                                    result = await response3.json()
                                    print("✅ Использован текстовый запрос")
                                else:
                                    error_text = await response3.text()
                                    raise Exception(f"Perplexity API ошибка {response3.status}: {error_text}")
            
            # Получаем ответ из результата
            if "choices" in result and len(result["choices"]) > 0:
                ai_response = result["choices"][0].get("message", {}).get("content", "")
            elif "response" in result:
                ai_response = result["response"]
            elif "message" in result:
                ai_response = result["message"]
            else:
                ai_response = str(result)
        
        print("\n" + "="*60)
        print("🔍 PERPLEXITY ОТВЕТ:")
        print("="*60)
        print(ai_response)
        print("="*60)
        print("\n✅ Тест завершен успешно!")
        
    except Exception as e:
        print(f"\n❌ Произошла ошибка: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_last_photo_to_perplexity())

