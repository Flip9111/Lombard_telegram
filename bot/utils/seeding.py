import os
import json
import hashlib
from datetime import datetime
from typing import Optional

from aiogram.client.bot import Bot
from aiogram.enums import ParseMode
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger
from sqlalchemy import select

from bot.database.crud.user_crud import UserCRUD
from bot.database.crud.evaluation_crud import EvaluationSessionCRUD
from bot.database.crud.evaluation_message_crud import EvaluationMessageCRUD
from bot.database.database import SessionLocal, EvaluationSession, User
from bot.settings import TIMEZONE

async def seed_test_evaluation(bot: Bot) -> None:
    """
    Создаёт тестовую pending-оценку и отправляет её оценщику.
    Включается флагом окружения: SEED_TEST_EVALUATION=1
    Опционально: 
      TEST_EVALUATOR_TG_ID=<telegram id оценщика>
      TEST_OPERATOR_TG_ID=<telegram id оператора-отправителя>
    """
    if os.getenv("SEED_TEST_EVALUATION") != "1":
        return

    test_evaluator_tg = os.getenv("TEST_EVALUATOR_TG_ID")
    test_operator_tg = os.getenv("TEST_OPERATOR_TG_ID")
    
    async with SessionLocal() as session:
        session.expire_on_commit = False
        
        # 1) Если уже есть тестовая pending оценка — не плодим новые
        existing_stmt = (
            select(EvaluationSession)
            .where(EvaluationSession.status == EvaluationSessionCRUD.STATUS_PENDING)
            .where(EvaluationSession.lot_code.like("TEST-%"))
            .order_by(EvaluationSession.created_at.desc())
        )
        existing = (await session.execute(existing_stmt)).scalars().first()
        
        if existing:
            request_id = existing.id
            lot_label = existing.lot_label
            lot_code = existing.lot_code
            logger.info(f"[SEED] Используем существующую тестовую оценку #{request_id} ({lot_code})")
        else:
            # 2) Берём оператора из БД (конкретного или любого)
            if test_operator_tg:
                # Используем указанного оператора
                operator_stmt = select(User).where(User.t_id == int(test_operator_tg))
                operator = (await session.execute(operator_stmt)).scalars().first()
                if not operator:
                    logger.warning(f"[SEED] Оператор с t_id={test_operator_tg} не найден в БД.")
                    return
            else:
                # Берём любого оператора
                operator_stmt = select(User).where(User.role == "operator")
                operator = (await session.execute(operator_stmt)).scalars().first()
                if not operator:
                    logger.warning("[SEED] В БД нет операторов — тестовую оценку не создаю.")
                    return
            
            # Извлекаем данные оператора в примитивы (правило из DEVELOPMENT_RULES.md)
            operator_u_id = operator.u_id
            operator_t_id = operator.t_id or 0
            
            started_at = datetime.now(TIMEZONE)
            item_label = "ТЕСТ"
            seed = f"{item_label}|{started_at.isoformat()}"
            digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:8].upper()
            lot_code = f"TEST-{started_at.strftime('%Y%m%d%H%M%S')}-{digest}"
            lot_label = f"Лот {item_label} - {started_at.strftime('%d.%m.%Y %H:%M')}"
            
            # 3) Создаём pending-сессию
            request = await EvaluationSessionCRUD.create_request(
                session,
                operator_id=operator_u_id,
                lot_code=lot_code,
                lot_label=lot_label,
                custom_item_name="Тестовый товар",
            )
            request_id = request.id
            
            # 4) Загружаем реальный шаблон из файла evaluations
            template_data = None
            filled_attributes = {}
            filled_defect_tabs = {}
            
            try:
                from bot.settings import TEMPLATES_DIR
                eval_dir = TEMPLATES_DIR / "evaluations"
                
                # Берём первый попавшийся evaluation файл
                eval_files = list(eval_dir.glob("evaluation_*.json"))
                if eval_files:
                    import json
                    with open(eval_files[0], 'r', encoding='utf-8') as f:
                        eval_data = json.load(f)
                    
                    # Извлекаем template и device данные
                    template_info = eval_data.get("template", {})
                    device_info = eval_data.get("device", {})
                    
                    template_data = {
                        "basic_info": {
                            "object_id": template_info.get("object_id"),
                            "title": template_info.get("title", "Тестовый товар"),
                            "category_path": template_info.get("category_path", "Техника/Телефоны"),
                            "product_attributes": [
                                {"name": "model", "label": "Модель"},
                                {"name": "color", "label": "Цвет"},
                                {"name": "memory", "label": "Объем памяти"},
                            ],
                        },
                        "defect_tabs": []
                    }
                    
                    # Извлекаем атрибуты устройства
                    device_attrs = device_info.get("attributes", {})
                    filled_attributes = {
                        "model": device_attrs.get("Модель", "Test Device"),
                        "color": device_attrs.get("Цвет", "Черный"),
                        "memory": device_attrs.get("Объем памяти", "128GB"),
                    }
                    
                    # Извлекаем дефекты
                    device_defects = device_info.get("defects", {})
                    for tab_id, tab_data in device_defects.items():
                        tab_name = tab_id.replace("tab-", "").replace("-", " ").title()
                        template_data["defect_tabs"].append({
                            "tab_id": tab_id,
                            "tab_name": tab_name,
                            "sort_order": len(template_data["defect_tabs"]) + 1
                        })
                        
                        defect_details = tab_data.get("defect_details", {})
                        filled_defect_tabs[tab_id] = {
                            "defect_details": {}
                        }
                        
                        for item_id, item_data in defect_details.items():
                            filled_defect_tabs[tab_id]["defect_details"][item_id] = {
                                "criterion_title": item_data.get("criterion_title", "Дефект"),
                                "label": item_data.get("label", "Не указано"),
                                "is_custom": False,
                                "selected_option_id": item_data.get("option_id", ""),
                            }
                    
                    logger.info(f"[SEED] Загружен шаблон: {template_info.get('title')}, object_id={template_info.get('object_id')}")
            except Exception as e:
                logger.error(f"[SEED] Ошибка загрузки шаблона: {e}")
                # Fallback к простому шаблону
                template_data = {
                    "basic_info": {
                        "title": "Тестовый девайс",
                        "category_path": "Тест/Категория",
                        "product_attributes": [
                            {"name": "model", "label": "Модель"},
                        ],
                    },
                    "defect_tabs": [
                        {"tab_id": "body", "tab_name": "Корпус", "sort_order": 1},
                    ],
                }
                filled_attributes = {"model": "Test Device"}
                filled_defect_tabs = {
                    "body": {
                        "defect_details": {
                            "scratches": {
                                "criterion_title": "Царапины",
                                "label": "Небольшие",
                                "is_custom": False,
                                "selected_option_id": "",
                            }
                        }
                    }
                }
            
            evaluation_details = {
                "template_data": template_data,
                "filled_attributes": filled_attributes,
                "filled_defect_tabs": filled_defect_tabs,
            }
            
            # 5) Кладём в системное сообщение — это критично для интерфейса оценщика
            await EvaluationMessageCRUD.create_message(
                session,
                request_id,
                sender_role="system",
                sender_tg_id=operator_t_id,
                message_type="system",
                text=f"[EVALUATION_DATA] {json.dumps(evaluation_details, ensure_ascii=False)}",
            )
            
            logger.info(f"[SEED] Создана тестовая оценка #{request_id} ({lot_code})")
    
    # 6) Определяем кому отправлять
    if test_evaluator_tg:
        recipients = [int(test_evaluator_tg)]
    else:
        async with SessionLocal() as session:
            evaluators_stmt = select(User).where(User.role == "evaluator")
            evaluators = (await session.execute(evaluators_stmt)).scalars().all()
            # Извлекаем t_id в примитивы внутри сессии
            recipients = [e.t_id for e in evaluators if e.t_id]
    
    if not recipients:
        logger.warning("[SEED] Нет оценщиков для отправки тестовой оценки.")
        return
    
    # 7) Отправляем оценщику кнопку принятия
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Принять оценку", callback_data=f"evaluation_accept_{request_id}")
    builder.adjust(1)
    accept_markup = builder.as_markup()
    
    for tg_id in recipients:
        try:
            await bot.send_message(
                tg_id,
                "🔔 <b>Новый запрос на оценку</b>\n\n"
                f"📦 <b>Лот:</b> {lot_label}\n"
                f"🔖 <b>Код:</b> <code>{lot_code}</code>\n\n"
                "Нажмите кнопку ниже, чтобы принять оценку.",
                reply_markup=accept_markup,
                parse_mode=ParseMode.HTML,
            )
            logger.info(f"[SEED] Тестовая оценка #{request_id} отправлена оценщику {tg_id}")
        except Exception as e:
            logger.error(f"[SEED] Не удалось отправить тестовую оценку оценщику {tg_id}: {e}")

