import base64
import io
import asyncio
import aiohttp
from PIL import Image
import pytesseract

from aiogram import Dispatcher, F
from aiogram.enums import ContentType
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message

from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.settings import Env, CALL_CMD_AI_ASSISTANT


class AIAssistantSG(StatesGroup):
    WAITING_FOR_PHOTO = State()


def register_handlers(dp: Dispatcher):
    dp.message.register(hnd_cmd_ai_assistant, F.text == CALL_CMD_AI_ASSISTANT)
    dp.message.register(handler_photo, AIAssistantSG.WAITING_FOR_PHOTO, F.content_type == ContentType.PHOTO)
    dp.message.register(handler_no_photo, AIAssistantSG.WAITING_FOR_PHOTO)


async def hnd_cmd_ai_assistant(msg: Message, state: FSMContext):
    """Обработчик нажатия кнопки AI помощник"""
    async with SessionLocal() as db:
        if await UserCRUD.in_ban_tg(db, msg.from_user.id):
            await msg.answer("Ошибка")
            return
    
    await msg.answer("📸 Пожалуйста, отправьте фото для анализа. Я проанализирую его с помощью AI.")
    await state.set_state(AIAssistantSG.WAITING_FOR_PHOTO)


async def handler_no_photo(msg: Message, state: FSMContext):
    """Обработчик неверного типа сообщения (не фото)"""
    if msg.text == CALL_CMD_AI_ASSISTANT:
        await state.clear()
        await msg.answer("📸 Пожалуйста, отправьте фото для анализа. Я проанализирую его с помощью AI.")
        await state.set_state(AIAssistantSG.WAITING_FOR_PHOTO)
        return
    
    await msg.answer("❌ Пожалуйста, отправьте фото. Для выхода используйте /cancel или нажмите кнопку меню.")


async def recognize_text_from_image(photo_data: bytes) -> str:
    """Распознает текст с изображения с помощью OCR"""
    try:
        # Загружаем изображение из байтов
        image = Image.open(io.BytesIO(photo_data))
        
        # Конвертируем в RGB, если необходимо
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # Распознаем текст с помощью pytesseract
        # Запускаем в executor, так как pytesseract синхронный
        loop = asyncio.get_event_loop()
        recognized_text = await loop.run_in_executor(
            None,
            pytesseract.image_to_string,
            image,
            'rus+eng'  # Поддержка русского и английского языков
        )
        
        # Очищаем текст от лишних пробелов и переносов строк
        recognized_text = ' '.join(recognized_text.split())
        
        return recognized_text if recognized_text else ""
    except pytesseract.TesseractNotFoundError:
        # Tesseract OCR не установлен
        return ""
    except Exception as e:
        # Если OCR не сработал по другой причине, возвращаем пустую строку
        return ""


async def handler_photo(msg: Message, state: FSMContext):
    """Обработчик получения фото и отправки в DeepSeek API"""
    processing_msg = None
    try:
        # Получаем самое большое фото
        photo = msg.photo[-1]
        
        # Отправляем сообщение о начале обработки
        processing_msg = await msg.answer("🔄 Обрабатываю фото...")
        
        # Скачиваем фото напрямую через API Telegram
        file_info = await msg.bot.get_file(photo.file_id)
        
        if not file_info.file_path:
            await processing_msg.edit_text("❌ Ошибка: не удалось получить путь к файлу.")
            await state.clear()
            return
        
        # Скачиваем файл через прямой запрос к Telegram API
        file_url = f"https://api.telegram.org/file/bot{msg.bot.token}/{file_info.file_path}"
        
        async with aiohttp.ClientSession() as session:
            async with session.get(file_url) as response:
                if response.status != 200:
                    await processing_msg.edit_text("❌ Ошибка: не удалось скачать файл с сервера Telegram.")
                    await state.clear()
                    return
                photo_data = await response.read()
        
        # Распознаем текст на изображении с помощью OCR
        await processing_msg.edit_text("🔍 Распознаю текст на изображении...")
        recognized_text = await recognize_text_from_image(photo_data)
        
        # Конвертируем в base64 для возможной отправки в API
        photo_base64 = base64.b64encode(photo_data).decode('utf-8')
        
        # Получаем API ключ
        api_key = getattr(Env, 'DEEPSEEK_API_KEY', None)
        if not api_key:
            await processing_msg.edit_text("❌ Ошибка: API ключ не настроен. Обратитесь к администратору.")
            await state.clear()
            return
        
        # Отправляем в DeepSeek API
        # Получаем описание от пользователя (если есть подпись к фото)
        user_prompt = msg.caption if msg.caption else "Опиши это фото подробно. Что на нём изображено?"
        
        # Формируем запрос с распознанным текстом
        await processing_msg.edit_text("🤖 Отправляю данные в DeepSeek API...")
        
        # Создаем промпт с распознанным текстом
        if recognized_text:
            full_prompt = f"""{user_prompt}

Распознанный текст с изображения:
{recognized_text}

Проанализируй изображение и ответь на вопрос пользователя, учитывая распознанный текст."""
        else:
            full_prompt = f"""{user_prompt}

На изображении текст не обнаружен. 
Пользователь прислал фото размером {len(photo_data)} байт (JPEG формат). 
Помоги ответить на вопрос пользователя."""
        
        # Используем стандартный chat endpoint
        vision_url = "https://api.deepseek.com/v1/chat/completions"
        
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        # Пробуем сначала с изображением, если не работает - отправляем только текст
        async with aiohttp.ClientSession() as session:
            # Вариант 1: Формат с image_base64 напрямую
            payload1 = {
                "prompt": full_prompt,
                "image_base64": photo_base64,
                "model": "deepseek-chat"
            }
            
            async with session.post(vision_url, json=payload1, headers=headers, timeout=aiohttp.ClientTimeout(total=60)) as response1:
                if response1.status == 200:
                    result = await response1.json()
                else:
                    # Вариант 2: OpenAI-compatible формат с image_url
                    payload2 = {
                        "model": "deepseek-chat",
                        "messages": [
                            {
                                "role": "system",
                                "content": "Ты полезный AI ассистент. Анализируй изображения подробно и отвечай на русском языке."
                            },
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": full_prompt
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
                    
                    async with session.post(vision_url, json=payload2, headers=headers, timeout=aiohttp.ClientTimeout(total=60)) as response2:
                        if response2.status == 200:
                            result = await response2.json()
                        else:
                            # Вариант 3: Отправляем только текстовый запрос с распознанным текстом
                            payload3 = {
                                "model": "deepseek-chat",
                                "messages": [
                                    {
                                        "role": "system",
                                        "content": "Ты полезный AI ассистент. Отвечай на русском языке."
                                    },
                                    {
                                        "role": "user",
                                        "content": full_prompt
                                    }
                                ],
                                "stream": False
                            }
                            async with session.post(vision_url, json=payload3, headers=headers, timeout=aiohttp.ClientTimeout(total=60)) as response3:
                                if response3.status == 200:
                                    result = await response3.json()
                                else:
                                    raise Exception(f"DeepSeek API ошибка {response3.status}: {await response3.text()}")
            
            # Получаем ответ из результата
            if "choices" in result and len(result["choices"]) > 0:
                ai_response = result["choices"][0].get("message", {}).get("content", "")
            elif "response" in result:
                ai_response = result["response"]
            elif "message" in result:
                ai_response = result["message"]
            else:
                ai_response = str(result)
        
        # Формируем итоговый ответ с информацией о распознанном тексте
        if recognized_text:
            # Показываем распознанный текст только если он достаточно длинный
            text_preview = recognized_text[:500] + ('...' if len(recognized_text) > 500 else '') if len(recognized_text) > 100 else recognized_text
            final_response = f"📝 Распознанный текст:\n{text_preview}\n\n🤖 AI ответ:\n\n{ai_response}"
        else:
            final_response = f"🤖 AI ответ:\n\n{ai_response}\n\n⚠️ На изображении текст не обнаружен."
        
        # Отправляем ответ пользователю
        await processing_msg.edit_text(final_response)
        
        await state.clear()
        
    except Exception as e:
        error_msg = f"❌ Произошла ошибка при обработке фото: {str(e)}"
        try:
            if processing_msg:
                await processing_msg.edit_text(error_msg)
            else:
                await msg.answer(error_msg)
        except:
            await msg.answer(error_msg)
        await state.clear()


def register_ai_assistant(dp: Dispatcher):
    register_handlers(dp)

