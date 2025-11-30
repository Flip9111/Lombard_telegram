import pytest
import json
import asyncio
import os
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from sqlalchemy import select
from aiogram.types import Message, CallbackQuery, User as TgUser, Chat
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey

from bot.database.database import User, EvaluationSession, Category, Brand, Model, ItemTemplate, EvaluationMessage
from bot.database.crud.evaluation_crud import EvaluationSessionCRUD
from bot.evaluation_chat import handlers as evaluation_handlers
from bot.evaluation_chat.routers import selection, defects, session
# Import routers to patch if necessary, but mainly we use handlers from the main module or routers
from bot.evaluation_chat.routers.common import EvaluationSetupStates, EvaluatorAssessmentStates

# --- Logging Infrastructure ---

class TestLogger:
    def __init__(self, filepath="evaluation_test_log.txt"):
        self.filepath = filepath
        # Clear previous log
        with open(self.filepath, "w", encoding="utf-8") as f:
            f.write(f"Test started at {datetime.now()}\n")
            f.write("="*50 + "\n\n")

    def log(self, actor: str, action: str, details: str = ""):
        timestamp = datetime.now().strftime("%H:%M:%S")
        message = f"[{timestamp}] {actor}: {action}"
        if details:
            message += f"\n   > {details}"
        
        print(message)  # Print to console for realtime feedback
        with open(self.filepath, "a", encoding="utf-8") as f:
            f.write(message + "\n\n")

test_logger = TestLogger()

# --- Dummy Bot & Objects ---

class DummyBot:
    def __init__(self):
        self.sent_messages = []
        self.id = 123456789  # Bot ID

    async def send_message(self, chat_id, text, reply_markup=None, parse_mode=None, **kwargs):
        test_logger.log("BOT", f"Send Message to {chat_id}", f"Text: {text}\nMarkup: {reply_markup}")
        self.sent_messages.append({
            "chat_id": chat_id,
            "text": text,
            "reply_markup": reply_markup,
            "kwargs": kwargs
        })
        return SimpleNamespace(message_id=len(self.sent_messages))

    async def send_photo(self, chat_id, photo, caption=None, reply_markup=None, **kwargs):
        test_logger.log("BOT", f"Send Photo to {chat_id}", f"Caption: {caption}")
        return SimpleNamespace(message_id=len(self.sent_messages))

    async def edit_message_text(self, text, chat_id=None, message_id=None, reply_markup=None, **kwargs):
        test_logger.log("BOT", f"Edit Message {message_id} in {chat_id}", f"New Text: {text}")
        return SimpleNamespace(message_id=message_id)
        
class DummyMessage:
    def __init__(self, user_id: int, bot: DummyBot, text: str = None, chat_type="private"):
        self.from_user = TgUser(id=user_id, is_bot=False, first_name="TestUser")
        self.chat = Chat(id=user_id, type=chat_type)
        self.bot = bot
        self.text = text
        self.message_id = 999
        self.content_type = "text" if text else "unknown"

    async def answer(self, text: str, reply_markup=None, parse_mode=None, **kwargs):
        test_logger.log("BOT (Answer)", f"Reply to {self.from_user.id}", f"Text: {text}")
        self.bot.sent_messages.append({
            "chat_id": self.from_user.id,
            "text": text,
            "reply_markup": reply_markup
        })
    
    async def edit_text(self, text: str, reply_markup=None, parse_mode=None, **kwargs):
        test_logger.log("BOT (Edit)", f"Edit message for {self.from_user.id}", f"Text: {text}")

class DummyCallbackQuery:
    def __init__(self, user_id: int, bot: DummyBot, data: str, message: DummyMessage = None):
        self.id = "cb_1"
        self.from_user = TgUser(id=user_id, is_bot=False, first_name="TestUser")
        self.bot = bot
        self.data = data
        self.message = message or DummyMessage(user_id, bot)
    
    async def answer(self, text: str = None, show_alert: bool = False):
        details = f"Text: {text}, Alert: {show_alert}" if text else "Ack"
        test_logger.log("BOT (Callback Answer)", f"Answer to {self.from_user.id}", details)

# --- Mock Data Seeding ---

async def seed_database(session):
    # Create Users
    operator = User(t_id=1001, username="operator", first_name="Operator", role="operator")
    evaluator = User(t_id=2001, username="evaluator", first_name="Evaluator", role="evaluator")
    session.add_all([operator, evaluator])
    await session.flush()
    
    # Create Category Structure
    cat = Category(name="Телефоны")
    session.add(cat)
    await session.flush()
    
    cat_apple = Category(name="Apple", parent_id=cat.id)
    session.add(cat_apple)
    await session.flush()
    
    # Create Brand/Model
    brand = Brand(name="Apple")
    session.add(brand)
    await session.flush()
    
    model = Model(model_name="iPhone 13", brand_id=brand.id, category_id=cat_apple.id)
    session.add(model)
    await session.flush()
    
    # Create Template
    template_data = {
        "basic_info": {
            "title": "iPhone 13 128GB",
            "object_id": "iphone-13-128",
            "category_path": "Телефоны/Apple",
            "model": "iPhone 13"
        },
        "defect_tabs": [
            {
                "tab_id": "screen",
                "tab_name": "Экран",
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
            },
             {
                "tab_id": "body",
                "tab_name": "Корпус",
                "sort_order": 2,
                "items": [
                    {
                        "item_id": "dents",
                        "title": "Вмятины",
                        "sort_order": 1,
                        "options": [
                            {"option_id": "none", "label": "Нет", "sort_order": 1},
                            {"option_id": "visible", "label": "Есть", "sort_order": 2}
                        ]
                    }
                ]
            }
        ]
    }
    
    template = ItemTemplate(
        object_id="iphone-13-128",
        category_path="Телефоны/Apple",
        title="iPhone 13 128GB",
        template_data=template_data
    )
    session.add(template)
    await session.commit()
    
    return {
        "operator_id": 1001,
        "evaluator_id": 2001,
        "category_id": cat.id,
        "category_apple_id": cat_apple.id,
        "brand_id": brand.id,
        "model_id": model.id,
        "template_obj_id": "iphone-13-128"
    }

# --- Test ---

@pytest.mark.asyncio
async def test_full_cycle_evaluation(session_factory, monkeypatch):
    # Patch SessionLocal in handlers
    monkeypatch.setattr(evaluation_handlers, "SessionLocal", session_factory)
    monkeypatch.setattr(selection, "SessionLocal", session_factory)
    monkeypatch.setattr(session, "SessionLocal", session_factory)
    
    # Patch ItemTemplateLoader to use DB (already does, but ensuring)
    # Patch TemplateLoader fallback to return nothing or our mock if needed
    
    async with session_factory() as db_session:
        ids = await seed_database(db_session)
        operator_id = ids["operator_id"]
        evaluator_id = ids["evaluator_id"]
        category_apple_id = ids["category_apple_id"]
        template_obj_id = ids["template_obj_id"]

    bot = DummyBot()
    
    # Setup FSM Context
    from aiogram.fsm.storage.memory import MemoryStorage
    storage = MemoryStorage()
    
    def get_state_context(user_id, chat_id=None):
        if chat_id is None: chat_id = user_id
        key = StorageKey(bot_id=bot.id, chat_id=chat_id, user_id=user_id)
        return FSMContext(storage=storage, key=key)

    # 1. Operator Starts Evaluation
    test_logger.log("TEST", "--- STEP 1: Operator starts evaluation ---")
    op_state = get_state_context(operator_id)
    message = DummyMessage(operator_id, bot, text="начать оценку")
    
    await evaluation_handlers.start_evaluation(message, op_state)
    
    # 2. Operator Selects Category (Apple)
    test_logger.log("TEST", "--- STEP 2: Operator selects category ---")
    # Mocking the flow: start_evaluation -> choosing_category
    # We need to simulate clicking the category button.
    # Assuming start_evaluation shows root categories.
    # "Телефоны" -> "Apple"
    # We'll skip to selecting "Apple" directly for brevity if needed, but let's try to follow flow.
    
    # Simulate clicking "Телефоны" (assuming it has ID from seed)
    # Wait, I didn't capture the category ID for "Телефоны", let me fetch it or just assume.
    # Actually, the test setup returned IDs.
    
    # But wait, the category selection logic is recursive.
    # Let's assume the operator navigates to "Apple" directly via callbacks.
    # First callback: select "Телефоны"
    # Second callback: select "Apple"
    
    # Actually, let's simulate directly selecting the final category to save steps, 
    # or just follow the "choosing_category" handler.
    
    # We need to verify state is choosing_category
    assert await op_state.get_state() == EvaluationSetupStates.choosing_category
    
    # Click "Телефоны" (Parent)
    cat_id = ids["category_id"]
    cb = DummyCallbackQuery(operator_id, bot, data=f"eval_cat:{cat_id}")
    await selection.handle_category_choice(cb, op_state)
    
    # Click "Apple" (Subcategory)
    cat_apple_id = ids["category_apple_id"]
    cb = DummyCallbackQuery(operator_id, bot, data=f"eval_cat:{cat_apple_id}")
    await selection.handle_category_choice(cb, op_state)
    
    # Now it should show templates
    assert await op_state.get_state() == EvaluationSetupStates.choosing_template
    
    # 3. Operator Selects Template
    test_logger.log("TEST", "--- STEP 3: Operator selects template ---")
    cb = DummyCallbackQuery(operator_id, bot, data=f"eval_template:{template_obj_id}")
    await selection.handle_template_choice(cb, op_state)
    
    # Now filling card (attributes -> defects)
    # The handler calls `_start_filling_card` which likely checks attributes.
    # Our template has no attributes, so it might go straight to defects?
    # Let's check state.
    state_str = await op_state.get_state()
    test_logger.log("TEST", f"State after template choice: {state_str}")
    
    # If there are no required attributes, it might go to defects or summary?
    # `_start_filling_card` logic in `attributes.py` (not fully read) but typically iterates attributes.
    # If empty attributes, likely finishes attributes and goes to defects.
    
    # Let's assume we are at `choosing_defect_tab` or `filling_defects`.
    # Wait, I need to import attributes router to ensure `_start_filling_card` works?
    # It is imported inside the handler function in `selection.py`.
    
    # Let's assume we are at defects.
    # We need to fill defects.
    
    # 4. Operator Fills Defects
    test_logger.log("TEST", "--- STEP 4: Operator fills defects ---")
    
    # Select "Screen" tab
    cb = DummyCallbackQuery(operator_id, bot, data="defect_tab:screen")
    await defects.handle_defect_tab_choice(cb, op_state)
    
    # Select "Scratches" criterion (index 0:0) - Tab 0, Item 0
    cb = DummyCallbackQuery(operator_id, bot, data="defect_crit:0:0")
    await defects.handle_criterion_choice(cb, op_state)
    
    # Select "Minor" option (index 1)
    cb = DummyCallbackQuery(operator_id, bot, data="defect_opt:0:0:1")
    await defects.handle_defect_option_choice(cb, op_state)
    
    # It might ask for photo. "Minor" (index 1) doesn't require photo in my seed?
    # options: [none, minor].
    # I didn't specify `requires_photo`. Default False.
    # It asks "Attach photo" or "Continue without".
    # State: waiting_optional_photo
    
    # Skip photo
    cb = DummyCallbackQuery(operator_id, bot, data="back_to_criteria:0")
    await defects.handle_back_to_criteria(cb, op_state) # Handled by handle_back_to_criteria?
    # Wait, the "Skip" button in `handle_defect_option_choice` calls `back_to_criteria`.
    
    # Finish Tab "Screen"
    cb = DummyCallbackQuery(operator_id, bot, data="finish_tab:0")
    await defects.handle_finish_tab(cb, op_state)
    
    # Finish Defects
    cb = DummyCallbackQuery(operator_id, bot, data="finish_defects")
    await defects.handle_finish_defects(cb, op_state)
    
    # 5. Operator Sends to Evaluator
    test_logger.log("TEST", "--- STEP 5: Operator sends to evaluator ---")
    cb = DummyCallbackQuery(operator_id, bot, data="send_to_evaluator")
    await defects.handle_send_to_evaluator(cb, op_state)
    
    # Check that evaluator received notification
    # The last sent message by bot should be to evaluator
    last_msg = bot.sent_messages[-1]
    test_logger.log("CHECK", f"Last message to: {last_msg['chat_id']}")
    assert last_msg['chat_id'] == evaluator_id
    # assert "Запрос на оценку" in last_msg['text']
    
    # Extract Request ID from callback data in markup
    # The button is "evaluation_accept_{request_id}"
    markup = last_msg['reply_markup']
    accept_data = None
    for row in markup.inline_keyboard:
        for btn in row:
            if btn.callback_data.startswith("evaluation_accept_"):
                accept_data = btn.callback_data
                break
    
    assert accept_data is not None
    request_id = int(accept_data.split("_")[-1])
    test_logger.log("INFO", f"Request ID: {request_id}")
    
    # 6. Evaluator Accepts
    test_logger.log("TEST", "--- STEP 6: Evaluator accepts ---")
    eval_state = get_state_context(evaluator_id)
    cb = DummyCallbackQuery(evaluator_id, bot, data=accept_data)
    await evaluation_handlers.accept_evaluation(cb)
    
    # Evaluator should receive "Start Assessment" button (or similar)
    # Check messages to evaluator
    # accept_evaluation sends: "Вы приняли оценку" (answer), notification started, and detailed questionnaire.
    # The detailed questionnaire has "start_assessment:{session_id}" button?
    # Actually, `_send_evaluation_details_to_evaluator` sends it.
    # Let's find the callback data.
    # It's likely "start_assessment:{session_id}"
    
    # Find the message with start assessment button
    start_assessment_data = None
    for msg in reversed(bot.sent_messages):
        if msg['chat_id'] == evaluator_id and msg.get('reply_markup'):
            for row in msg['reply_markup'].inline_keyboard:
                for btn in row:
                    if btn.callback_data.startswith("start_assessment"):
                        start_assessment_data = btn.callback_data
                        break
        if start_assessment_data: break
        
    assert start_assessment_data is not None
    
    # 7. Evaluator Starts Assessment
    test_logger.log("TEST", "--- STEP 7: Evaluator starts assessment ---")
    cb = DummyCallbackQuery(evaluator_id, bot, data=start_assessment_data)
    await evaluation_handlers.handle_start_assessment(cb, eval_state)
    
    assert await eval_state.get_state() == EvaluatorAssessmentStates.waiting_base_price
    
    # 8. Evaluator Enters Base Price
    test_logger.log("TEST", "--- STEP 8: Evaluator enters base price ---")
    msg = DummyMessage(evaluator_id, bot, text="50000")
    await evaluation_handlers.handle_base_price(msg, eval_state)
    
    # Now assessing defects.
    # State should be waiting_defect_deduction (because it immediately shows the first defect)
    assert await eval_state.get_state() == EvaluatorAssessmentStates.waiting_defect_deduction
    
    # 9. Evaluator Assesses Defect (Scratches)
    test_logger.log("TEST", "--- STEP 9: Evaluator assesses defect ---")
    msg = DummyMessage(evaluator_id, bot, text="2000")
    await evaluation_handlers.handle_defect_deduction(msg, eval_state)
    
    # Now waiting for comment/photo or skip
    assert await eval_state.get_state() == EvaluatorAssessmentStates.waiting_defect_comment
    
    # Skip extras
    cb = DummyCallbackQuery(evaluator_id, bot, data="skip_extras")
    await evaluation_handlers.handle_skip_extras(cb, eval_state)
    
    # Are there more defects? No, only one was filled.
    # So it should show summary.
    
    # 10. Evaluator Sends Result
    test_logger.log("TEST", "--- STEP 10: Evaluator sends result ---")
    # Find "send_assessment" button in the last message to evaluator
    send_data = "send_assessment"
    cb = DummyCallbackQuery(evaluator_id, bot, data=send_data)
    await evaluation_handlers.handle_send_assessment(cb, eval_state)
    
    # 11. Operator Receives Result and Applies
    test_logger.log("TEST", "--- STEP 11: Operator accepts result ---")
    # Check message to operator
    # Last message to operator
    last_op_msg = None
    for msg in reversed(bot.sent_messages):
        if msg['chat_id'] == operator_id:
            last_op_msg = msg
            break
            
    assert last_op_msg is not None
    assert "Результат оценки" in last_op_msg['text']
    
    # Find "accept_and_close" button
    accept_close_data = None
    for row in last_op_msg['reply_markup'].inline_keyboard:
        for btn in row:
            if btn.callback_data.startswith("accept_and_close:"):
                accept_close_data = btn.callback_data
                break
                
    assert accept_close_data is not None
    
    # Operator clicks Accept
    cb = DummyCallbackQuery(operator_id, bot, data=accept_close_data)
    await evaluation_handlers.handle_accept_and_close(cb)
    
    test_logger.log("TEST", "--- TEST COMPLETED SUCCESSFULLY ---")


