╔══════════════════════════════════════════════════════════════════════════════╗
║                   ИНСТРУКЦИЯ ПО РАБОТЕ С DEEPSEEK API                        ║
║              Руководство для программистов проекта Lombard                    ║
╚══════════════════════════════════════════════════════════════════════════════╝

Версия: 1.0
Дата создания: 20.11.2024
Проект: Lombard Bot (v1.0.4)

═══════════════════════════════════════════════════════════════════════════════
  ОГЛАВЛЕНИЕ
═══════════════════════════════════════════════════════════════════════════════

1. Введение
2. Настройка API ключа
3. Базовая структура запроса
4. Формат сообщений (messages)
5. Работа с промптами
6. Обработка ответов от DeepSeek
7. Работа с OCR и фотографиями
8. Обработка ошибок
9. Логирование запросов
10. Готовые примеры кода
11. Частые ошибки и их решения
12. Чек-лист перед отправкой в продакшн

═══════════════════════════════════════════════════════════════════════════════
  1. ВВЕДЕНИЕ
═══════════════════════════════════════════════════════════════════════════════

DeepSeek API - это OpenAI-совместимый API для работы с AI моделями.
В нашем проекте DeepSeek используется для:
  • Анализа фотографий товаров
  • Автоматического заполнения атрибутов товаров
  • Обработки текста с изображений (через OCR)
  • AI-ассистента для пользователей

Основной endpoint: https://api.deepseek.com/v1/chat/completions
Модель: deepseek-chat

═══════════════════════════════════════════════════════════════════════════════
  2. НАСТРОЙКА API КЛЮЧА
═══════════════════════════════════════════════════════════════════════════════

2.1. Добавление ключа в .env файл
─────────────────────────────────

Откройте файл ruslombardbot.env или test.env и добавьте:

DEEPSEEK_API_KEY=sk-ваш_ключ_здесь

ВАЖНО: Ключ должен начинаться с "sk-"


2.2. Получение ключа в коде
─────────────────────────────

from bot.settings import Env

api_key = getattr(Env, 'DEEPSEEK_API_KEY', None)
if not api_key:
    # Обработка ошибки: ключ не настроен
    logger.error("API ключ DeepSeek не настроен")
    return


2.3. Проверка наличия ключа
─────────────────────────────

ВСЕГДА проверяйте наличие ключа перед отправкой запроса:

if not api_key or api_key.strip() == "":
    await message.answer("❌ API ключ не настроен. Обратитесь к администратору.")
    return

═══════════════════════════════════════════════════════════════════════════════
  3. БАЗОВАЯ СТРУКТУРА ЗАПРОСА
═══════════════════════════════════════════════════════════════════════════════

3.1. URL и заголовки
─────────────────────

URL = "https://api.deepseek.com/v1/chat/completions"

HEADERS = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}


3.2. Минимальный payload
─────────────────────────

payload = {
    "model": "deepseek-chat",
    "messages": [
        {
            "role": "system",
            "content": "Ты полезный AI ассистент."
        },
        {
            "role": "user",
            "content": "Здесь ваш вопрос"
        }
    ],
    "stream": False
}

ВАЖНО: 
  - Параметр "stream" должен быть False для синхронных ответов
  - Параметр "model" ОБЯЗАТЕЛЕН и должен быть "deepseek-chat"


3.3. Отправка запроса (async)
───────────────────────────────

import aiohttp

async with aiohttp.ClientSession() as session:
    async with session.post(
        URL,
        json=payload,
        headers=HEADERS,
        timeout=aiohttp.ClientTimeout(total=120)  # 120 секунд таймаут
    ) as response:
        if response.status != 200:
            error_text = await response.text()
            logger.error(f"Ошибка DeepSeek API: {response.status}, {error_text}")
            return None
        
        result = await response.json()

═══════════════════════════════════════════════════════════════════════════════
  4. ФОРМАТ СООБЩЕНИЙ (messages)
═══════════════════════════════════════════════════════════════════════════════

4.1. Типы ролей
────────────────

messages = [
    {
        "role": "system",      # Системная инструкция (определяет поведение AI)
        "content": "..."
    },
    {
        "role": "user",        # Сообщение пользователя
        "content": "..."
    },
    {
        "role": "assistant",   # Ответ AI (для контекста истории)
        "content": "..."
    }
]

ПРАВИЛО: Всегда начинайте с system роли, затем user.


4.2. Примеры system промптов
──────────────────────────────

# Для JSON ответов (РЕКОМЕНДУЕТСЯ для структурированных данных):
"Ты AI ассистент для заполнения характеристик товаров. 
Анализируй текст и возвращай ТОЛЬКО JSON без дополнительных комментариев."

# Для общения с пользователем:
"Ты полезный AI ассистент. Отвечай на русском языке, 
будь дружелюбным и помогай пользователям."

# Для анализа изображений (с OCR текстом):
"Ты AI ассистент для анализа товаров. 
Тебе будет предоставлен распознанный текст с фото. 
Извлеки из него нужную информацию и верни в формате JSON."


4.3. Примеры user промптов
────────────────────────────

# Для заполнения атрибутов:
f"""Проанализируй распознанный текст с фото товара и заполни следующие атрибуты. 
Верни ответ ТОЛЬКО в формате JSON, без дополнительного текста.

Атрибуты для заполнения:
- Модель (обязательно)
- Объем памяти
- IMEI (обязательно)
- Цвет

Распознанный текст с фото:
{recognized_text}

Формат ответа (JSON):
{{
  "attributes": {{
    "название_атрибута": "значение",
    ...
  }}
}}

Если какой-то атрибут невозможно определить из текста, верни null для него."""

ВАЖНЫЕ ПРИНЦИПЫ:
  ✓ Явно указывайте формат ожидаемого ответа
  ✓ Повторяйте требование "ТОЛЬКО JSON" несколько раз
  ✓ Давайте пример структуры ответа
  ✓ Указывайте, что делать с неизвестными значениями (null)

═══════════════════════════════════════════════════════════════════════════════
  5. РАБОТА С ПРОМПТАМИ
═══════════════════════════════════════════════════════════════════════════════

5.1. Структура хорошего промпта
─────────────────────────────────

1. КОНТЕКСТ: что нужно сделать
2. ДАННЫЕ: исходная информация для анализа
3. ФОРМАТ: как должен выглядеть ответ (с примером!)
4. УСЛОВИЯ: что делать в особых случаях

Пример:

prompt = f"""ЗАДАЧА: Заполни атрибуты товара на основе текста.

ДАННЫЕ:
Распознанный текст: {recognized_text}

АТРИБУТЫ:
{attributes_list}

ФОРМАТ ОТВЕТА (строго JSON):
{{
  "attributes": {{
    "Модель": "значение или null",
    "IMEI": "значение или null"
  }}
}}

ПРАВИЛА:
- Возвращай ТОЛЬКО JSON, без текста
- Если атрибут не найден, используй null
- Не придумывай значения, используй только данные из текста"""


5.2. Ошибки в промптах (НЕ делайте так!)
──────────────────────────────────────────

❌ ПЛОХО:
prompt = "Заполни атрибуты"  # Слишком общо, нет данных, нет формата

❌ ПЛОХО:
prompt = f"Вот текст: {text}. Верни JSON с атрибутами"  
# Нет списка атрибутов, нет примера формата

❌ ПЛОХО:
prompt = "Проанализируй фото"
# Нельзя отправить фото напрямую, нужен OCR текст!

✓ ХОРОШО:
prompt = f"""Заполни следующие атрибуты на основе текста.

Атрибуты: {attrs_list}
Текст: {recognized_text}

Формат (только JSON):
{{"attributes": {{"название": "значение"}}}}"""

═══════════════════════════════════════════════════════════════════════════════
  6. ОБРАБОТКА ОТВЕТОВ ОТ DEEPSEEK
═══════════════════════════════════════════════════════════════════════════════

6.1. Структура ответа
──────────────────────

{
    "id": "chatcmpl-...",
    "object": "chat.completion",
    "created": 1234567890,
    "model": "deepseek-chat",
    "choices": [
        {
            "index": 0,
            "message": {
                "role": "assistant",
                "content": "текст ответа или JSON"
            },
            "finish_reason": "stop"
        }
    ],
    "usage": {
        "prompt_tokens": 100,
        "completion_tokens": 50,
        "total_tokens": 150
    }
}


6.2. Извлечение текста ответа
───────────────────────────────

result = await response.json()

# Безопасное извлечение ответа:
if "choices" in result and len(result["choices"]) > 0:
    ai_response = result["choices"][0].get("message", {}).get("content", "")
else:
    logger.warning(f"Неожиданный формат ответа: {result}")
    ai_response = str(result)  # Fallback


6.3. Парсинг JSON из ответа
─────────────────────────────

import json
import re

ai_filled_attrs = {}

try:
    # Метод 1: Поиск JSON с помощью регулярного выражения
    json_match = re.search(
        r'\{[^{}]*"attributes"[^{}]*\{[^{}]*\}[^{}]*\}', 
        ai_response, 
        re.DOTALL
    )
    
    if json_match:
        json_str = json_match.group(0)
        parsed = json.loads(json_str)
        ai_filled_attrs = parsed.get("attributes", {})
    else:
        # Метод 2: Парсинг всего ответа как JSON
        parsed = json.loads(ai_response)
        ai_filled_attrs = parsed.get("attributes", {})
    
    logger.info(f"Успешно распарсен JSON, получено {len(ai_filled_attrs)} атрибутов")
    
except (json.JSONDecodeError, KeyError) as e:
    logger.error(f"Ошибка парсинга JSON: {e}")
    logger.error(f"Ответ AI: {ai_response[:500]}")
    # Обработка ошибки (см. раздел 8)


6.4. Валидация полученных данных
──────────────────────────────────

# Проверяем, что получили хоть какие-то данные
if not ai_filled_attrs:
    logger.warning("DeepSeek вернул пустой словарь атрибутов")
    await message.answer("AI не смог определить атрибуты из текста.")
    return

# Фильтруем null значения
valid_attrs = {}
for attr_name, value in ai_filled_attrs.items():
    if value is not None and str(value).strip() != "":
        valid_attrs[attr_name] = str(value)

logger.info(f"Получено {len(valid_attrs)} валидных атрибутов")

═══════════════════════════════════════════════════════════════════════════════
  7. РАБОТА С OCR И ФОТОГРАФИЯМИ
═══════════════════════════════════════════════════════════════════════════════

ВАЖНО: DeepSeek API НЕ поддерживает прямую отправку изображений в формате
base64 для модели deepseek-chat. Используйте OCR для распознавания текста!


7.1. Скачивание фото из Telegram
──────────────────────────────────

# Получаем самое большое фото
photo = message.photo[-1]
file_info = await message.bot.get_file(photo.file_id)

if not file_info.file_path:
    logger.error("Не удалось получить путь к файлу")
    return

# Формируем URL для скачивания
file_url = f"https://api.telegram.org/file/bot{message.bot.token}/{file_info.file_path}"

# Скачиваем фото
import aiohttp

async with aiohttp.ClientSession() as session:
    async with session.get(file_url) as response:
        if response.status != 200:
            logger.error(f"Ошибка скачивания: {response.status}")
            return
        photo_data = await response.read()  # bytes


7.2. Распознавание текста с фото (OCR)
────────────────────────────────────────

ВАРИАНТ 1: EasyOCR (рекомендуется)

import easyocr
import asyncio
from PIL import Image
import io
import numpy as np

async def recognize_text_from_image(photo_data: bytes) -> str:
    try:
        # Загружаем изображение
        image = Image.open(io.BytesIO(photo_data))
        
        # Конвертируем в RGB
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # OCR в executor (синхронная библиотека)
        loop = asyncio.get_event_loop()
        
        def ocr_with_easyocr():
            reader = easyocr.Reader(['ru', 'en'], gpu=False)
            img_array = np.array(image)
            results = reader.readtext(img_array, detail=0)
            return ' '.join(results)
        
        recognized_text = await loop.run_in_executor(None, ocr_with_easyocr)
        
        # Очищаем текст
        recognized_text = ' '.join(recognized_text.split())
        
        return recognized_text if recognized_text else ""
        
    except ImportError:
        logger.error("EasyOCR не установлен: pip install easyocr")
        return ""
    except Exception as e:
        logger.error(f"Ошибка OCR: {e}")
        return ""


ВАРИАНТ 2: pytesseract (требует установки Tesseract)

import pytesseract
from PIL import Image
import io
import asyncio

async def recognize_text_from_image(photo_data: bytes) -> str:
    try:
        image = Image.open(io.BytesIO(photo_data))
        
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        loop = asyncio.get_event_loop()
        recognized_text = await loop.run_in_executor(
            None,
            pytesseract.image_to_string,
            image,
            'rus+eng'
        )
        
        return ' '.join(recognized_text.split())
        
    except pytesseract.TesseractNotFoundError:
        logger.error("Tesseract не установлен")
        return ""
    except Exception as e:
        logger.error(f"Ошибка OCR: {e}")
        return ""


7.3. Проверка результата OCR
──────────────────────────────

recognized_text = await recognize_text_from_image(photo_data)

if not recognized_text:
    logger.warning("OCR не смог распознать текст")
    await message.answer(
        "⚠️ Не удалось распознать текст на изображении. Попробуйте:\n"
        "• Сфотографировать более четко\n"
        "• Убрать блики и тени\n"
        "• Использовать фото с большим разрешением"
    )
    return

logger.info(f"OCR распознал {len(recognized_text)} символов")


7.4. Отправка распознанного текста в DeepSeek
───────────────────────────────────────────────

# После успешного OCR формируем промпт
prompt = f"""Проанализируй распознанный текст с фото товара.

Распознанный текст:
{recognized_text}

Заполни атрибуты: {attributes_list}

Верни JSON: {{"attributes": {{"название": "значение"}}}}"""

# И отправляем в DeepSeek (см. раздел 3)

═══════════════════════════════════════════════════════════════════════════════
  8. ОБРАБОТКА ОШИБОК
═══════════════════════════════════════════════════════════════════════════════

8.1. Ошибки HTTP (статус != 200)
──────────────────────────────────

if response.status != 200:
    error_text = await response.text()
    
    # Логируем для отладки
    logger.error(
        f"Ошибка DeepSeek API: "
        f"status={response.status}, "
        f"response={error_text[:500]}"
    )
    
    # Информируем пользователя
    if response.status == 401:
        await message.answer("❌ Ошибка авторизации API. Проверьте ключ.")
    elif response.status == 429:
        await message.answer("⏳ Превышен лимит запросов. Попробуйте позже.")
    elif response.status == 500:
        await message.answer("❌ Ошибка сервера DeepSeek. Попробуйте позже.")
    else:
        await message.answer(f"❌ Ошибка DeepSeek API: {response.status}")
    
    return None


8.2. Ошибки парсинга JSON
───────────────────────────

try:
    parsed = json.loads(ai_response)
    ai_filled_attrs = parsed.get("attributes", {})
    
except json.JSONDecodeError as e:
    logger.error(f"Ошибка парсинга JSON: {e}")
    logger.error(f"Ответ AI: {ai_response[:500]}")
    
    # Логируем для аудита
    logger.error(f"[AI_PARSE_ERROR] USER_ID={user_id} | ERROR={str(e)}")
    logger.error(f"[AI_PARSE_ERROR_RESPONSE] USER_ID={user_id} | RESPONSE: {ai_response}")
    
    # Информируем пользователя
    await message.answer(
        "⚠️ Не удалось распарсить ответ DeepSeek.\n"
        "Попробуйте еще раз или заполните атрибуты вручную.\n\n"
        f"Ответ AI: {ai_response[:300]}"
    )
    return None


8.3. Таймауты
──────────────

try:
    async with session.post(
        url,
        json=payload,
        headers=headers,
        timeout=aiohttp.ClientTimeout(total=120)  # 2 минуты
    ) as response:
        result = await response.json()
        
except asyncio.TimeoutError:
    logger.error("Таймаут при запросе к DeepSeek API")
    await message.answer(
        "⏳ Время ожидания ответа истекло.\n"
        "Попробуйте еще раз."
    )
    return None


8.4. Сетевые ошибки
────────────────────

try:
    async with session.post(...) as response:
        result = await response.json()
        
except aiohttp.ClientError as e:
    logger.error(f"Сетевая ошибка: {e}")
    await message.answer(
        "❌ Ошибка соединения с DeepSeek.\n"
        "Проверьте интернет-соединение."
    )
    return None


8.5. Общий обработчик ошибок
──────────────────────────────

try:
    # Весь код обработки
    ...
    
except Exception as e:
    logger.exception(f"Неожиданная ошибка: {e}")
    await message.answer(
        f"❌ Произошла ошибка при обработке: {str(e)}\n"
        "Обратитесь к администратору."
    )

═══════════════════════════════════════════════════════════════════════════════
  9. ЛОГИРОВАНИЕ ЗАПРОСОВ
═══════════════════════════════════════════════════════════════════════════════

9.1. Обязательные логи для аудита
───────────────────────────────────

# 1. Запрос к AI
logger.info(
    f"[AI_QUERY] "
    f"USER_ID={user_id} | "
    f"MODEL=deepseek/deepseek-chat | "
    f"ATTRS_COUNT={len(attrs_to_fill)} | "
    f"OCR_LENGTH={len(recognized_text)}"
)

# 2. Промпт (первые 500 символов)
logger.info(f"[AI_QUERY_PROMPT] USER_ID={user_id} | PROMPT: {prompt[:500]}...")

# 3. OCR результат (если используется)
logger.info(f"[OCR_RESULT] USER_ID={user_id} | TEXT_LENGTH={len(recognized_text)}")
logger.info(f"[OCR_TEXT_FULL] USER_ID={user_id} | TEXT: {recognized_text}")

# 4. Ответ от AI
logger.info(
    f"[AI_RESPONSE] "
    f"USER_ID={user_id} | "
    f"MODEL=deepseek/deepseek-chat | "
    f"RESPONSE_LENGTH={len(ai_response)}"
)
logger.info(f"[AI_RESPONSE_FULL] USER_ID={user_id} | RESPONSE: {ai_response}")

# 5. Результат заполнения
logger.info(
    f"[AI_FILL_RESULT] "
    f"USER_ID={user_id} | "
    f"MODEL=deepseek/deepseek-chat | "
    f"FILLED_ATTRS={len(updated_attrs)}"
)

for attr_name, attr_value in updated_attrs.items():
    logger.info(f"[AI_FILL_ATTR] USER_ID={user_id} | ATTR='{attr_name}' | VALUE='{attr_value}'")


9.2. Логи ошибок
─────────────────

# Ошибка парсинга JSON
logger.error(
    f"[AI_PARSE_ERROR] "
    f"USER_ID={user_id} | "
    f"MODEL=deepseek/deepseek-chat | "
    f"ERROR={str(e)}"
)
logger.error(f"[AI_PARSE_ERROR_RESPONSE] USER_ID={user_id} | RESPONSE: {ai_response}")
logger.error(f"[AI_PARSE_ERROR_OCR_TEXT] USER_ID={user_id} | OCR_TEXT: {recognized_text}")

# Неожиданный формат ответа
logger.warning(
    f"[AI_RESPONSE_ERROR] "
    f"USER_ID={user_id} | "
    f"UNEXPECTED_FORMAT: {response[:500]}"
)


9.3. Поиск логов
─────────────────

Все логи сохраняются в: bot/database/log.log

Примеры поиска (см. файл AI_LOGS_GUIDE.md):

# Все запросы пользователя:
grep "USER_ID=616538366" bot/database/log.log

# Все запросы к DeepSeek:
grep "MODEL=deepseek/" bot/database/log.log

# Ошибки парсинга:
grep "[AI_PARSE_ERROR]" bot/database/log.log

═══════════════════════════════════════════════════════════════════════════════
  10. ГОТОВЫЕ ПРИМЕРЫ КОДА
═══════════════════════════════════════════════════════════════════════════════

10.1. ПОЛНЫЙ ПРИМЕР: Заполнение атрибутов с OCR
─────────────────────────────────────────────────

import aiohttp
import asyncio
import json
import re
from bot.settings import Env
from loguru import logger

async def fill_attributes_with_deepseek(
    user_id: int,
    photo_data: bytes,
    attributes_to_fill: list
) -> dict:
    """
    Заполняет атрибуты товара с помощью DeepSeek и OCR.
    
    Args:
        user_id: ID пользователя (для логов)
        photo_data: Байты изображения
        attributes_to_fill: Список атрибутов [{"name": "...", "required": bool}, ...]
    
    Returns:
        dict: Словарь {attribute_name: value} или пустой dict при ошибке
    """
    
    # 1. Получаем API ключ
    api_key = getattr(Env, 'DEEPSEEK_API_KEY', None)
    if not api_key:
        logger.error(f"[DEEPSEEK] API ключ не настроен для пользователя {user_id}")
        return {}
    
    try:
        # 2. Распознаем текст с фото (OCR)
        logger.info(f"[DEEPSEEK] Запуск OCR для пользователя {user_id}")
        recognized_text = await recognize_text_from_image(photo_data)
        
        if not recognized_text:
            logger.warning(f"[DEEPSEEK] OCR не распознал текст для пользователя {user_id}")
            return {}
        
        logger.info(f"[OCR_RESULT] USER_ID={user_id} | TEXT_LENGTH={len(recognized_text)}")
        logger.info(f"[OCR_TEXT_FULL] USER_ID={user_id} | TEXT: {recognized_text}")
        
        # 3. Формируем промпт
        attrs_list = "\n".join([
            f"- {attr['name']}{' (обязательно)' if attr['required'] else ''}"
            for attr in attributes_to_fill
        ])
        
        prompt = f"""Проанализируй распознанный текст с фото товара и заполни следующие атрибуты. 
Верни ответ ТОЛЬКО в формате JSON, без дополнительного текста.

Атрибуты для заполнения:
{attrs_list}

Распознанный текст с фото:
{recognized_text}

Формат ответа (JSON):
{{
  "attributes": {{
    "название_атрибута": "значение",
    ...
  }}
}}

Если какой-то атрибут невозможно определить из текста, верни null для него."""
        
        # 4. Логируем запрос
        logger.info(
            f"[AI_QUERY] USER_ID={user_id} | "
            f"MODEL=deepseek/deepseek-chat | "
            f"ATTRS_COUNT={len(attributes_to_fill)} | "
            f"OCR_LENGTH={len(recognized_text)}"
        )
        logger.info(f"[AI_QUERY_PROMPT] USER_ID={user_id} | PROMPT: {prompt[:500]}...")
        
        # 5. Формируем запрос к DeepSeek
        url = "https://api.deepseek.com/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {
                    "role": "system",
                    "content": "Ты AI ассистент для заполнения характеристик товаров. "
                              "Анализируй текст и возвращай ТОЛЬКО JSON без дополнительных комментариев."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "stream": False
        }
        
        # 6. Отправляем запрос
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=120)
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(
                        f"[DEEPSEEK] Ошибка API для пользователя {user_id}: "
                        f"status={response.status}, response={error_text[:500]}"
                    )
                    return {}
                
                result = await response.json()
        
        # 7. Извлекаем ответ
        if "choices" in result and len(result["choices"]) > 0:
            ai_response = result["choices"][0].get("message", {}).get("content", "")
        else:
            logger.warning(f"[DEEPSEEK] Неожиданный формат ответа для пользователя {user_id}")
            logger.warning(f"[AI_RESPONSE_ERROR] USER_ID={user_id} | UNEXPECTED_FORMAT: {result}")
            return {}
        
        # 8. Логируем ответ
        logger.info(
            f"[AI_RESPONSE] USER_ID={user_id} | "
            f"MODEL=deepseek/deepseek-chat | "
            f"RESPONSE_LENGTH={len(ai_response)}"
        )
        logger.info(f"[AI_RESPONSE_FULL] USER_ID={user_id} | RESPONSE: {ai_response}")
        
        # 9. Парсим JSON
        try:
            json_match = re.search(
                r'\{[^{}]*"attributes"[^{}]*\{[^{}]*\}[^{}]*\}',
                ai_response,
                re.DOTALL
            )
            
            if json_match:
                json_str = json_match.group(0)
                parsed = json.loads(json_str)
            else:
                parsed = json.loads(ai_response)
            
            ai_filled_attrs = parsed.get("attributes", {})
            
        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"[AI_PARSE_ERROR] USER_ID={user_id} | MODEL=deepseek/deepseek-chat | ERROR={str(e)}")
            logger.error(f"[AI_PARSE_ERROR_RESPONSE] USER_ID={user_id} | RESPONSE: {ai_response}")
            logger.error(f"[AI_PARSE_ERROR_OCR_TEXT] USER_ID={user_id} | OCR_TEXT: {recognized_text}")
            return {}
        
        # 10. Валидация и фильтрация
        valid_attrs = {}
        for attr_name, value in ai_filled_attrs.items():
            if value is not None and str(value).strip() != "":
                valid_attrs[attr_name] = str(value)
        
        # 11. Логируем результат
        logger.info(
            f"[AI_FILL_RESULT] USER_ID={user_id} | "
            f"MODEL=deepseek/deepseek-chat | "
            f"FILLED_ATTRS={len(valid_attrs)}"
        )
        
        for attr_name, attr_value in valid_attrs.items():
            logger.info(f"[AI_FILL_ATTR] USER_ID={user_id} | ATTR='{attr_name}' | VALUE='{attr_value}'")
        
        return valid_attrs
        
    except asyncio.TimeoutError:
        logger.error(f"[DEEPSEEK] Таймаут для пользователя {user_id}")
        return {}
    
    except aiohttp.ClientError as e:
        logger.error(f"[DEEPSEEK] Сетевая ошибка для пользователя {user_id}: {e}")
        return {}
    
    except Exception as e:
        logger.exception(f"[DEEPSEEK] Неожиданная ошибка для пользователя {user_id}: {e}")
        return {}


# ИСПОЛЬЗОВАНИЕ:
# ───────────────

attributes = [
    {"name": "Модель", "required": True},
    {"name": "Объем памяти", "required": False},
    {"name": "IMEI", "required": True},
]

filled = await fill_attributes_with_deepseek(
    user_id=123456,
    photo_data=photo_bytes,
    attributes_to_fill=attributes
)

if filled:
    print(f"Заполнено атрибутов: {len(filled)}")
    for name, value in filled.items():
        print(f"  {name}: {value}")
else:
    print("Не удалось заполнить атрибуты")


10.2. ПРОСТОЙ ПРИМЕР: Текстовый запрос
────────────────────────────────────────

async def ask_deepseek_simple(question: str) -> str:
    """
    Простой текстовый запрос к DeepSeek.
    
    Args:
        question: Вопрос пользователя
    
    Returns:
        str: Ответ AI или пустая строка при ошибке
    """
    api_key = getattr(Env, 'DEEPSEEK_API_KEY', None)
    if not api_key:
        return ""
    
    url = "https://api.deepseek.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": "deepseek-chat",
        "messages": [
            {
                "role": "system",
                "content": "Ты полезный AI ассистент. Отвечай на русском языке."
            },
            {
                "role": "user",
                "content": question
            }
        ],
        "stream": False
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=60)
            ) as response:
                if response.status != 200:
                    return ""
                
                result = await response.json()
                
                if "choices" in result and len(result["choices"]) > 0:
                    return result["choices"][0]["message"]["content"]
                
                return ""
    
    except Exception as e:
        logger.error(f"Ошибка DeepSeek: {e}")
        return ""


# ИСПОЛЬЗОВАНИЕ:
# ───────────────

answer = await ask_deepseek_simple("Что такое Python?")
print(answer)


10.3. ПРИМЕР: AI помощник для пользователя
────────────────────────────────────────────

from aiogram import Router, F
from aiogram.types import Message
from aiogram.fsm.context import FSMContext

router = Router()

@router.message(F.text == "🤖 AI помощник")
async def handle_ai_assistant(message: Message, state: FSMContext):
    """Обработчик AI помощника"""
    user_id = message.from_user.id
    
    await message.answer("📝 Напишите свой вопрос, и AI ответит на него.")
    await state.set_state("waiting_for_question")


@router.message(F.text, StateFilter("waiting_for_question"))
async def handle_user_question(message: Message, state: FSMContext):
    """Обработчик вопроса пользователя"""
    user_id = message.from_user.id
    question = message.text
    
    # Показываем, что обрабатываем
    processing_msg = await message.answer("🤔 Думаю...")
    
    # Отправляем в DeepSeek
    answer = await ask_deepseek_simple(question)
    
    if answer:
        await processing_msg.edit_text(f"🤖 Ответ AI:\n\n{answer}")
    else:
        await processing_msg.edit_text("❌ Не удалось получить ответ от AI. Попробуйте позже.")
    
    await state.clear()

═══════════════════════════════════════════════════════════════════════════════
  11. ЧАСТЫЕ ОШИБКИ И ИХ РЕШЕНИЯ
═══════════════════════════════════════════════════════════════════════════════

11.1. Ошибка: "API key not configured"
───────────────────────────────────────

ПРИЧИНА: Не добавлен DEEPSEEK_API_KEY в .env файл

РЕШЕНИЕ:
1. Откройте ruslombardbot.env
2. Добавьте строку: DEEPSEEK_API_KEY=sk-ваш_ключ
3. Перезапустите бота


11.2. Ошибка: "401 Unauthorized"
─────────────────────────────────

ПРИЧИНА: Неверный API ключ

РЕШЕНИЕ:
1. Проверьте, что ключ начинается с "sk-"
2. Убедитесь, что ключ не содержит пробелов
3. Получите новый ключ на https://platform.deepseek.com/


11.3. Ошибка: "Model not found"
────────────────────────────────

ПРИЧИНА: Неверное название модели в payload

РЕШЕНИЕ:
Используйте только: "model": "deepseek-chat"
НЕ используйте: "deepseek-v2", "gpt-4", и т.д.


11.4. Ошибка: "Cannot parse JSON response"
───────────────────────────────────────────

ПРИЧИНА: AI вернул текст вместо JSON или некорректный JSON

РЕШЕНИЕ:
1. Улучшите промпт (добавьте "ТОЛЬКО JSON", дайте пример)
2. Используйте регулярное выражение для поиска JSON в ответе
3. Добавьте fallback на обработку текста


11.5. Ошибка: "OCR returned empty string"
──────────────────────────────────────────

ПРИЧИНА: 
- Плохое качество фото
- Не установлена библиотека OCR
- На фото нет текста

РЕШЕНИЕ:
1. Проверьте установку: pip install easyocr
2. Попросите пользователя отправить более четкое фото
3. Добавьте подсказку пользователю о требованиях к фото


11.6. Ошибка: "Timeout waiting for response"
──────────────────────────────────────────────

ПРИЧИНА: Долгий ответ от API или проблемы с сетью

РЕШЕНИЕ:
1. Увеличьте таймаут до 120-180 секунд
2. Добавьте retry механизм
3. Проверьте интернет-соединение сервера


11.7. Ошибка: "Base64 image not supported"
───────────────────────────────────────────

ПРИЧИНА: Попытка отправить изображение напрямую в API

РЕШЕНИЕ:
НЕ отправляйте base64 изображения!
Используйте OCR для распознавания текста, затем отправляйте текст.


11.8. Пустой словарь атрибутов
───────────────────────────────

ПРИЧИНА: AI не смог извлечь информацию из текста

РЕШЕНИЕ:
1. Проверьте качество OCR текста (логируйте его)
2. Улучшите промпт (добавьте примеры)
3. Дайте пользователю возможность заполнить вручную

═══════════════════════════════════════════════════════════════════════════════
  12. ЧЕК-ЛИСТ ПЕРЕД ОТПРАВКОЙ В ПРОДАКШН
═══════════════════════════════════════════════════════════════════════════════

ОБЯЗАТЕЛЬНЫЕ ПРОВЕРКИ:
─────────────────────────

☐ API ключ добавлен в .env и проверен
☐ Проверка наличия ключа перед каждым запросом
☐ Таймаут установлен (минимум 60 сек для текста, 120 для OCR)
☐ Все ошибки HTTP обрабатываются (401, 429, 500, и т.д.)
☐ Ошибки парсинга JSON обрабатываются с fallback
☐ Таймауты обрабатываются
☐ Сетевые ошибки обрабатываются
☐ Общий try/except блок добавлен
☐ Пользователь получает понятные сообщения об ошибках
☐ Модель указана как "deepseek-chat"
☐ Параметр "stream" установлен в False

ЛОГИРОВАНИЕ:
────────────

☐ [AI_QUERY] логируется перед запросом
☐ [AI_QUERY_PROMPT] логируется (первые 500 символов промпта)
☐ [AI_RESPONSE] логируется после получения ответа
☐ [AI_RESPONSE_FULL] логируется полный ответ
☐ [AI_FILL_RESULT] и [AI_FILL_ATTR] логируются результаты
☐ [AI_PARSE_ERROR] логируется при ошибках парсинга
☐ [OCR_RESULT] и [OCR_TEXT_FULL] логируются для OCR

ПРОМПТЫ:
────────

☐ System роль определена корректно
☐ Промпт содержит четкую инструкцию
☐ Формат ответа указан с примером
☐ Указано, что делать с неопределенными значениями (null)
☐ Повторено требование "ТОЛЬКО JSON" (если нужен JSON)
☐ Промпт не превышает разумную длину (~2000 токенов)

OCR (если используется):
────────────────────────

☐ Библиотека OCR установлена (easyocr или pytesseract)
☐ Обработка пустого результата OCR
☐ Подсказки пользователю о требованиях к фото
☐ Логирование распознанного текста
☐ Проверка длины распознанного текста

ОБРАБОТКА ОТВЕТОВ:
──────────────────

☐ Проверка формата ответа (наличие "choices")
☐ Парсинг JSON с использованием regex (если нужен JSON)
☐ Fallback на парсинг всего ответа как JSON
☐ Валидация полученных данных (проверка на null, пустые строки)
☐ Фильтрация невалидных значений
☐ Логирование результатов

ПОЛЬЗОВАТЕЛЬСКИЙ ОПЫТ:
──────────────────────

☐ Сообщение о начале обработки ("🔄 Обрабатываю...")
☐ Сообщения об ошибках понятны пользователю
☐ Есть возможность отмены операции
☐ Есть альтернативный путь при неудаче AI (ручное заполнение)
☐ Результаты показаны красиво и структурировано

ПРОИЗВОДИТЕЛЬНОСТЬ:
───────────────────

☐ Используется aiohttp для асинхронных запросов
☐ OCR запускается в executor (для синхронных библиотек)
☐ Нет блокирующих операций в async функциях
☐ Таймауты установлены адекватно задаче

БЕЗОПАСНОСТЬ:
─────────────

☐ API ключ НЕ хранится в коде (только в .env)
☐ API ключ НЕ логируется
☐ Пользовательские данные логируются с USER_ID
☐ Нет утечки системной информации пользователю

═══════════════════════════════════════════════════════════════════════════════
  ПОЛЕЗНЫЕ ССЫЛКИ
═══════════════════════════════════════════════════════════════════════════════

Документация DeepSeek API:
https://platform.deepseek.com/api-docs/

Получить API ключ:
https://platform.deepseek.com/api_keys

Документация OCR библиотек:
- EasyOCR: https://github.com/JaidedAI/EasyOCR
- Pytesseract: https://github.com/madmaze/pytesseract

Примеры в проекте:
- bot/ai_assistant/handlers.py (строки 83-254)
- bot/evaluation_chat/handlers.py (строки 6688-6948)

Логи проекта:
- bot/database/log.log
- AI_LOGS_GUIDE.md (руководство по логам)

═══════════════════════════════════════════════════════════════════════════════
  КОНТАКТЫ ДЛЯ ВОПРОСОВ
═══════════════════════════════════════════════════════════════════════════════

При возникновении проблем:
1. Проверьте логи: bot/database/log.log
2. Изучите AI_LOGS_GUIDE.md
3. Посмотрите примеры в коде (см. выше)
4. Обратитесь к текущему руководству

═══════════════════════════════════════════════════════════════════════════════
  ИСТОРИЯ ИЗМЕНЕНИЙ
═══════════════════════════════════════════════════════════════════════════════

v1.0 - 20.11.2024
  - Создание первой версии инструкции
  - Добавлены все основные разделы
  - Добавлены полные примеры кода
  - Добавлен чек-лист

═══════════════════════════════════════════════════════════════════════════════

                              КОНЕЦ ДОКУМЕНТА

═══════════════════════════════════════════════════════════════════════════════

