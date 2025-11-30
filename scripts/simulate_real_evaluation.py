import asyncio
import json
import random
import uuid
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from loguru import logger
from sqlalchemy import select

from aiogram.types import Message, CallbackQuery, User as TgUser, Chat
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.base import StorageKey

from bot.database.database import SessionLocal, User, Category, Brand, Model, ItemTemplate
from bot.evaluation_chat import handlers as evaluation_handlers
from bot.evaluation_chat.routers import selection, defects, session
from bot.evaluation_chat.routers.common import EvaluationSetupStates, EvaluatorAssessmentStates

# --- Logger ---
class SimulationLogger:
    def __init__(self, filepath="evaluation_test_log.txt"):
        self.filepath = filepath
        # Append mode ("a") instead of write ("w") to keep history
        with open(self.filepath, "a", encoding="utf-8") as f:
            f.write(f"\n\n--- Simulation started at {datetime.now()} ---\n")
            f.write("="*50 + "\n\n")

    def log(self, actor: str, action: str, details: str = ""):
        timestamp = datetime.now().strftime("%H:%M:%S")
        message = f"[{timestamp}] {actor}: {action}"
        if details:
            message += f"\n   > {details}"
        
        try:
            # Attempt to print normally
            print(message)
        except UnicodeEncodeError:
            # Force ASCII replacement for problematic characters
            clean_message = message.encode('ascii', errors='replace').decode('ascii')
            print(clean_message)
            
        with open(self.filepath, "a", encoding="utf-8") as f:
            f.write(message + "\n\n")

sim_logger = SimulationLogger()

# --- Dummy Bot ---
class DummyBot:
    def __init__(self):
        self.sent_messages = []
        self.id = 123456789

    async def send_message(self, chat_id, text, reply_markup=None, parse_mode=None, **kwargs):
        sim_logger.log("BOT", f"Send Message to {chat_id}", f"Text: {text}")
        self.sent_messages.append({
            "chat_id": chat_id,
            "text": text,
            "reply_markup": reply_markup,
            "kwargs": kwargs
        })
        return SimpleNamespace(message_id=len(self.sent_messages))

    async def send_photo(self, chat_id, photo, caption=None, reply_markup=None, **kwargs):
        sim_logger.log("BOT", f"Send Photo to {chat_id}", f"Caption: {caption}")
        self.sent_messages.append({
            "chat_id": chat_id,
            "text": f"[Photo] {caption}",
            "reply_markup": reply_markup,
        })
        return SimpleNamespace(message_id=len(self.sent_messages))

    async def edit_message_text(self, text, chat_id=None, message_id=None, reply_markup=None, **kwargs):
        sim_logger.log("BOT", f"Edit Message {message_id} in {chat_id}", f"New Text: {text}")
        return SimpleNamespace(message_id=message_id)

class DummyMessage:
    def __init__(self, user_id: int, bot: DummyBot, text: str = None):
        self.from_user = TgUser(id=user_id, is_bot=False, first_name=f"User{user_id}")
        self.chat = Chat(id=user_id, type="private")
        self.bot = bot
        self.text = text
        self.message_id = random.randint(1000, 9999)
        self.content_type = "text" if text else "unknown"
        self.photo = None

    async def answer(self, text: str, reply_markup=None, parse_mode=None, **kwargs):
        sim_logger.log("BOT (Answer)", f"Reply to {self.from_user.id}", f"Text: {text}")
        self.bot.sent_messages.append({
            "chat_id": self.from_user.id,
            "text": text,
            "reply_markup": reply_markup
        })

    async def edit_text(self, text: str, reply_markup=None, parse_mode=None, **kwargs):
        sim_logger.log("BOT (Edit)", f"Edit message for {self.from_user.id}", f"Text: {text}")

class DummyCallbackQuery:
    def __init__(self, user_id: int, bot: DummyBot, data: str, message: DummyMessage = None):
        self.id = f"cb_{random.randint(1000,9999)}"
        self.from_user = TgUser(id=user_id, is_bot=False, first_name=f"User{user_id}")
        self.bot = bot
        self.data = data
        self.message = message or DummyMessage(user_id, bot)
    
    async def answer(self, text: str = None, show_alert: bool = False):
        details = f"Text: {text}, Alert: {show_alert}" if text else "Ack"
        sim_logger.log("BOT (Callback Answer)", f"Answer to {self.from_user.id}", details)

# --- Database Setup (Idempotent) ---
async def setup_real_db():
    """Ensure necessary data exists in the REAL database without duplicating"""
    
    async with SessionLocal() as session:
        # 1. Ensure Users
        # Use fixed IDs to avoid creating new users every run if possible, 
        # or check by username.
        
        # Operator
        operator_tg_id = 1000001
        stmt = select(User).where(User.t_id == operator_tg_id)
        operator = (await session.execute(stmt)).scalars().first()
        if not operator:
            operator = User(
                t_id=operator_tg_id, 
                username="sim_operator", 
                first_name="SimOperator", 
                role="operator"
            )
            session.add(operator)
            await session.flush()
            sim_logger.log("DB", "Created Operator user")
        else:
            # Ensure role is correct
            if operator.role != "operator":
                operator.role = "operator"
                session.add(operator)
        
        # Evaluator
        evaluator_tg_id = 2000001
        stmt = select(User).where(User.t_id == evaluator_tg_id)
        evaluator = (await session.execute(stmt)).scalars().first()
        if not evaluator:
            evaluator = User(
                t_id=evaluator_tg_id, 
                username="sim_evaluator", 
                first_name="SimEvaluator", 
                role="evaluator"
            )
            session.add(evaluator)
            await session.flush()
            sim_logger.log("DB", "Created Evaluator user")
        else:
             if evaluator.role != "evaluator":
                evaluator.role = "evaluator"
                session.add(evaluator)

        # 2. Ensure Category "Simulation"
        stmt = select(Category).where(Category.name == "Simulation")
        cat = (await session.execute(stmt)).scalars().first()
        if not cat:
            cat = Category(name="Simulation")
            session.add(cat)
            await session.flush()
        
        # 3. Ensure Brand "SimBrand"
        stmt = select(Brand).where(Brand.name == "SimBrand")
        brand = (await session.execute(stmt)).scalars().first()
        if not brand:
            brand = Brand(name="SimBrand")
            session.add(brand)
            await session.flush()
        
        # 4. Ensure Model "SimModel X"
        stmt = select(Model).where(Model.model_name == "SimModel X")
        model = (await session.execute(stmt)).scalars().first()
        if not model:
            model = Model(model_name="SimModel X", brand_id=brand.id, category_id=cat.id)
            session.add(model)
            await session.flush()
            
        # 5. Ensure ItemTemplate
        obj_id = "sim-model-x"
        stmt = select(ItemTemplate).where(ItemTemplate.object_id == obj_id)
        template = (await session.execute(stmt)).scalars().first()
        
        template_data = {
            "basic_info": {
                "title": "SimModel X 128GB",
                "object_id": obj_id,
                "category_path": "Simulation",
                "model": "SimModel X"
            },
            "defect_tabs": [
                {
                    "tab_id": "body",
                    "tab_name": "Корпус",
                    "sort_order": 1,
                    "items": [
                        {
                            "item_id": "scratches",
                            "title": "Царапины",
                            "sort_order": 1,
                            "options": [
                                {"option_id": "none", "label": "Нет", "sort_order": 1},
                                {"option_id": "minor", "label": "Мелкие", "sort_order": 2}
                            ]
                        }
                    ]
                }
            ]
        }
        
        if not template:
            template = ItemTemplate(
                object_id=obj_id,
                category_path="Simulation",
                title="SimModel X 128GB",
                template_data=template_data
            )
            session.add(template)
            sim_logger.log("DB", "Created ItemTemplate")
        
        # Refresh objects to ensure they are bound and have IDs
        # Note: after commit, session expires objects. Accessing them triggers reload.
        # Since we are in async session, implicit reload might fail if not awaited properly 
        # or if using accessing attributes outside of async context.
        # But here we are inside async with SessionLocal, so it should be fine IF we refresh them explicitly.
        
        # Better to return IDs we collected before commit, or explicitly refresh.
        # Let's grab IDs before commit or re-query.
        
        # Re-querying just to be safe and get IDs
        cat_id = cat.id
        operator_id = operator.t_id
        evaluator_id = evaluator.t_id
        
        await session.commit()
        
        return {
            "operator_tg_id": operator_id,
            "evaluator_tg_id": evaluator_id,
            "category_id": cat_id,
            "template_obj_id": obj_id
        }

# --- Main Simulation Flow ---
async def run_simulation():
    logger.info("Starting simulation...")
    ids = await setup_real_db()
    
    operator_id = ids["operator_tg_id"]
    evaluator_id = ids["evaluator_tg_id"]
    template_obj_id = ids["template_obj_id"]
    
    bot = DummyBot()
    storage = MemoryStorage()
    
    def get_state_context(user_id):
        key = StorageKey(bot_id=bot.id, chat_id=user_id, user_id=user_id)
        return FSMContext(storage=storage, key=key)
    
    # 1. Start
    sim_logger.log("FLOW", "Step 1: Operator starts")
    op_state = get_state_context(operator_id)
    msg = DummyMessage(operator_id, bot, "начать оценку")
    await evaluation_handlers.start_evaluation(msg, op_state)
    
    # 2. Select Category (Skip navigation, simulate direct template selection)
    # Assuming user navigated there.
    sim_logger.log("FLOW", "Step 2: Operator selects template directly")
    # Need to set category path in state first to simulate navigation
    await op_state.update_data(category_path=[{"id": ids["category_id"], "name": "Simulation"}])
    await op_state.set_state(EvaluationSetupStates.choosing_template)
    
    cb = DummyCallbackQuery(operator_id, bot, f"eval_template:{template_obj_id}")
    await selection.handle_template_choice(cb, op_state)
    
    # 3. Defects
    sim_logger.log("FLOW", "Step 3: Operator fills defects")
    # Enter tab
    cb = DummyCallbackQuery(operator_id, bot, "defect_tab:body")
    await defects.handle_defect_tab_choice(cb, op_state)
    # Select criterion
    cb = DummyCallbackQuery(operator_id, bot, "defect_crit:0:0")
    await defects.handle_criterion_choice(cb, op_state)
    # Select option (Minor)
    cb = DummyCallbackQuery(operator_id, bot, "defect_opt:0:0:1")
    await defects.handle_defect_option_choice(cb, op_state)
    # Skip photo
    cb = DummyCallbackQuery(operator_id, bot, "back_to_criteria:0")
    await defects.handle_back_to_criteria(cb, op_state)
    # Finish tab
    cb = DummyCallbackQuery(operator_id, bot, "finish_tab:0")
    await defects.handle_finish_tab(cb, op_state)
    # Finish defects
    cb = DummyCallbackQuery(operator_id, bot, "finish_defects")
    await defects.handle_finish_defects(cb, op_state)
    
    # 4. Send to Evaluator
    sim_logger.log("FLOW", "Step 4: Send to Evaluator")
    cb = DummyCallbackQuery(operator_id, bot, "send_to_evaluator")
    await defects.handle_send_to_evaluator(cb, op_state)
    
    # Find request ID
    last_msg = bot.sent_messages[-1]
    markup = last_msg['reply_markup']
    accept_data = None
    if markup:
        for row in markup.inline_keyboard:
            for btn in row:
                if "evaluation_accept_" in btn.callback_data:
                    accept_data = btn.callback_data
                    break
    
    if not accept_data:
        sim_logger.log("ERROR", "Could not find accept button for evaluator")
        return

    # 5. Evaluator Accepts
    sim_logger.log("FLOW", "Step 5: Evaluator accepts")
    eval_state = get_state_context(evaluator_id)
    cb = DummyCallbackQuery(evaluator_id, bot, accept_data)
    await evaluation_handlers.accept_evaluation(cb)
    
    # Find Start Assessment button
    start_data = None
    # Search recent messages to evaluator
    for m in reversed(bot.sent_messages):
        if m['chat_id'] == evaluator_id and m['reply_markup']:
             for row in m['reply_markup'].inline_keyboard:
                for btn in row:
                    if "start_assessment" in btn.callback_data:
                        start_data = btn.callback_data
                        break
    
    if not start_data:
        sim_logger.log("ERROR", "Could not find start_assessment button")
        return

    # 6. Start Assessment
    sim_logger.log("FLOW", "Step 6: Start Assessment")
    cb = DummyCallbackQuery(evaluator_id, bot, start_data)
    await evaluation_handlers.handle_start_assessment(cb, eval_state)
    
    # 7. Base Price
    sim_logger.log("FLOW", "Step 7: Base Price")
    msg = DummyMessage(evaluator_id, bot, "100000")
    await evaluation_handlers.handle_base_price(msg, eval_state)
    
    # 8. Defect Assessment
    sim_logger.log("FLOW", "Step 8: Defect Deduction")
    msg = DummyMessage(evaluator_id, bot, "5000")
    await evaluation_handlers.handle_defect_deduction(msg, eval_state)
    
    # Skip extras
    cb = DummyCallbackQuery(evaluator_id, bot, "skip_extras")
    await evaluation_handlers.handle_skip_extras(cb, eval_state)
    
    # 9. Send Result
    sim_logger.log("FLOW", "Step 9: Send Result")
    cb = DummyCallbackQuery(evaluator_id, bot, "send_assessment")
    await evaluation_handlers.handle_send_assessment(cb, eval_state)
    
    # 10. Operator Accepts
    sim_logger.log("FLOW", "Step 10: Operator Accepts")
    # Find accept button
    accept_close_data = None
    for m in reversed(bot.sent_messages):
        if m['chat_id'] == operator_id and m.get('reply_markup'):
             for row in m['reply_markup'].inline_keyboard:
                for btn in row:
                    if "accept_and_close" in btn.callback_data:
                        accept_close_data = btn.callback_data
                        break
    
    if accept_close_data:
        cb = DummyCallbackQuery(operator_id, bot, accept_close_data)
        await evaluation_handlers.handle_accept_and_close(cb)
        sim_logger.log("SUCCESS", "Deal closed successfully")
    else:
        sim_logger.log("ERROR", "Could not find accept_and_close button")

if __name__ == "__main__":
    # Ensure we are running in an event loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(run_simulation())
    finally:
        loop.close()

