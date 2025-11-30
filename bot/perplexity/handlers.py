import base64
import io
import aiohttp

from aiogram import Dispatcher, F
from aiogram.enums import ContentType
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message

from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal
from bot.settings import Env, CALL_CMD_PERPLEXITY


class PerplexitySG(StatesGroup):
    WAITING_FOR_MESSAGE = State()
    WAITING_FOR_PHOTO = State()


def register_handlers(dp: Dispatcher):
    dp.message.register(hnd_cmd_perplexity, F.text == CALL_CMD_PERPLEXITY)
    dp.message.register(handler_perplexity_message, PerplexitySG.WAITING_FOR_MESSAGE)
    dp.message.register(handler_perplexity_photo, PerplexitySG.WAITING_FOR_PHOTO, F.content_type == ContentType.PHOTO)
    dp.message.register(handler_perplexity_no_photo, PerplexitySG.WAITING_FOR_PHOTO)


async def hnd_cmd_perplexity(msg: Message, state: FSMContext):
    """Обработчик нажатия кнопки AI Perplexity"""
    async with SessionLocal() as db:
        if await UserCRUD.in_ban_tg(db, msg.from_user.id):
            await msg.answer("Ошибка")
            return
    
    await msg.answer(
        "🔍 Выберите, что вы хотите сделать:\n\n"
        "📝 Отправьте текстовое сообщение для вопроса\n"
        "📸 Отправьте фото для анализа изображения"
    )
    await state.set_state(PerplexitySG.WAITING_FOR_MESSAGE)


async def handler_perplexity_message(msg: Message, state: FSMContext):
    """Обработчик получения текстового сообщения и отправки в Perplexity API"""
    processing_msg = None
    try:
        # Если отправлено фото - обрабатываем как фото
        if msg.photo:
            await handler_perplexity_photo_internal(msg, state)
            return
        
        # Проверяем, что это текстовое сообщение
        if not msg.text:
            await msg.answer("❌ Пожалуйста, отправьте текстовое сообщение или фото. Для выхода используйте /cancel или нажмите кнопку меню.")
            return
        
        # Проверяем, что пользователь не нажал другую кнопку меню
        from bot.settings import (
            CALL_CMD_ESTIMATE, CALL_CMD_MANAGE_EVALUATIONS, 
            CALL_CMD_VIEW_HISTORY, CALL_CMD_RESET_EVALUATIONS,
            CALL_CMD_AI_ASSISTANT, CALL_CMD_NEAREST_OFFICE,
            CALL_CMD_ASK_QUESTION, CALL_CMD_DIALOGUES
        )
        
        menu_buttons = [
            CALL_CMD_PERPLEXITY, CALL_CMD_ESTIMATE, CALL_CMD_MANAGE_EVALUATIONS,
            CALL_CMD_VIEW_HISTORY, CALL_CMD_RESET_EVALUATIONS, CALL_CMD_AI_ASSISTANT,
            CALL_CMD_NEAREST_OFFICE, CALL_CMD_ASK_QUESTION, CALL_CMD_DIALOGUES
        ]
        
        if msg.text in menu_buttons:
            await state.clear()
            if msg.text == CALL_CMD_PERPLEXITY:
                await msg.answer("💬 Задайте ваш вопрос. Я найду ответ с помощью Perplexity AI.")
                await state.set_state(PerplexitySG.WAITING_FOR_MESSAGE)
            return
        
        # Отправляем сообщение о начале обработки
        processing_msg = await msg.answer("🔄 Обрабатываю запрос...")
        
        # Получаем API ключ
        api_key = getattr(Env, 'PERPLEXITY_API_KEY', None)
        if not api_key:
            await processing_msg.edit_text("❌ Ошибка: API ключ Perplexity не настроен. Обратитесь к администратору.")
            await state.clear()
            return
        
        # Проверяем формат ключа - должен начинаться с 'sk-'
        if not api_key.startswith('sk-'):
            api_key = f"sk-{api_key}"
        
        # Отправляем в Perplexity API
        perplexity_url = "https://api.artemox.com/v1/chat/completions"
        
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "sonar-reasoning",
            "messages": [
                {
                    "role": "user",
                    "content": msg.text
                }
            ],
            "stream": False
        }
        
        # Отправляем запрос к Perplexity API
        async with aiohttp.ClientSession() as session:
            async with session.post(
                perplexity_url, 
                json=payload, 
                headers=headers, 
                timeout=aiohttp.ClientTimeout(total=120)
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    raise Exception(f"Perplexity API ошибка {response.status}: {error_text}")
                
                result = await response.json()
        
        # Получаем ответ из результата
        if "choices" in result and len(result["choices"]) > 0:
            ai_response = result["choices"][0].get("message", {}).get("content", "")
        elif "response" in result:
            ai_response = result["response"]
        elif "message" in result:
            ai_response = result["message"]
        else:
            ai_response = str(result)
        
        # Отправляем ответ пользователю
        await processing_msg.edit_text(f"🔍 Perplexity ответ:\n\n{ai_response}")
        
        await state.clear()
        
    except Exception as e:
        error_msg = f"❌ Произошла ошибка при обработке запроса: {str(e)}"
        try:
            if processing_msg:
                await processing_msg.edit_text(error_msg)
            else:
                await msg.answer(error_msg)
        except:
            await msg.answer(error_msg)
        await state.clear()


async def handler_perplexity_photo(msg: Message, state: FSMContext):
    """Обработчик получения фото для Perplexity"""
    await handler_perplexity_photo_internal(msg, state)


async def handler_perplexity_no_photo(msg: Message, state: FSMContext):
    """Обработчик неверного типа сообщения (не фото) в режиме ожидания фото"""
    if msg.text == CALL_CMD_PERPLEXITY:
        await state.clear()
        await hnd_cmd_perplexity(msg, state)
        return
    
    if msg.text:
        # Если прислали текст - обрабатываем как текстовое сообщение
        await handler_perplexity_message(msg, state)
        return
    
    await msg.answer("❌ Пожалуйста, отправьте фото или текстовое сообщение. Для выхода используйте /cancel или нажмите кнопку меню.")


async def handler_perplexity_photo_internal(msg: Message, state: FSMContext):
    """Внутренняя функция обработки фото для Perplexity API"""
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
        
        # Конвертируем в base64
        photo_base64 = base64.b64encode(photo_data).decode('utf-8')
        
        # Получаем API ключ
        api_key = getattr(Env, 'PERPLEXITY_API_KEY', None)
        if not api_key:
            await processing_msg.edit_text("❌ Ошибка: API ключ Perplexity не настроен. Обратитесь к администратору.")
            await state.clear()
            return
        
        # Получаем описание от пользователя (если есть подпись к фото)
        user_prompt = msg.caption if msg.caption else "Опиши это фото подробно. Что на нём изображено?"
        
        # Отправляем в Perplexity API
        perplexity_url = "https://api.artemox.com/v1/chat/completions"
        
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        # Пробуем использовать модель с поддержкой vision через OpenAI-compatible формат
        # Сначала пробуем sonar-reasoning, затем sonar (которая успешно работает в тестах)
        async with aiohttp.ClientSession() as session:
            # Вариант 1: sonar-reasoning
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
            
            async with session.post(
                perplexity_url, 
                json=payload1, 
                headers=headers, 
                timeout=aiohttp.ClientTimeout(total=120)
            ) as response1:
                if response1.status == 200:
                    result = await response1.json()
                else:
                    # Вариант 2: модель sonar (которая успешно работает)
                    await processing_msg.edit_text("⚠️ Пробую другую модель...")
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
                    
                    async with session.post(
                        perplexity_url,
                        json=payload2,
                        headers=headers,
                        timeout=aiohttp.ClientTimeout(total=120)
                    ) as response2:
                        if response2.status == 200:
                            result = await response2.json()
                        else:
                            # Вариант 3: Fallback - только текстовый запрос
                            error_text = await response2.text()
                            await processing_msg.edit_text("⚠️ Модель не поддерживает изображения напрямую. Пробую текстовый запрос...")
                            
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
                            
                            async with session.post(
                                perplexity_url,
                                json=payload3,
                                headers=headers,
                                timeout=aiohttp.ClientTimeout(total=120)
                            ) as response3:
                                if response3.status != 200:
                                    error_text = await response3.text()
                                    raise Exception(f"Perplexity API ошибка {response3.status}: {error_text}")
                                result = await response3.json()
        
        # Получаем ответ из результата
        if "choices" in result and len(result["choices"]) > 0:
            ai_response = result["choices"][0].get("message", {}).get("content", "")
        elif "response" in result:
            ai_response = result["response"]
        elif "message" in result:
            ai_response = result["message"]
        else:
            ai_response = str(result)
        
        # Отправляем ответ пользователю
        await processing_msg.edit_text(f"🔍 Perplexity ответ:\n\n{ai_response}")
        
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


def register_perplexity(dp: Dispatcher):
    register_handlers(dp)

