import pytest
from types import SimpleNamespace
from sqlalchemy import select

from bot.database.database import User, EvaluationSession
from bot.database.crud.evaluation_crud import EvaluationSessionCRUD
from bot.evaluation_chat import handlers as evaluation_handlers


class DummyBot:
    def __init__(self) -> None:
        self.sent_messages: list[dict] = []

    async def send_message(self, chat_id, text, reply_markup=None, **kwargs) -> None:  # noqa: ANN001, ANN003
        self.sent_messages.append(
            {
                "chat_id": chat_id,
                "text": text,
                "reply_markup": reply_markup,
            }
        )


class DummyMessage:
    def __init__(self, user_id: int, bot: DummyBot, text: str | None = None) -> None:
        self.from_user = SimpleNamespace(id=user_id)
        self.bot = bot
        self.text = text
        self.answers: list[str] = []
        self.reply_markups: list = []

    async def answer(self, text: str, **kwargs) -> None:  # noqa: ANN003
        self.answers.append(text)
        self.reply_markups.append(kwargs.get("reply_markup"))


class DummyCallbackMessage:
    def __init__(self) -> None:
        self.edited_texts: list[str] = []
        self.answers: list[str] = []

    async def edit_text(self, text: str, **kwargs) -> None:  # noqa: ANN003
        self.edited_texts.append(text)

    async def answer(self, text: str, **kwargs) -> None:  # noqa: ANN003
        self.answers.append(text)


class DummyCallback:
    def __init__(
        self,
        request_id: int,
        user_id: int,
        bot: DummyBot,
        message: DummyCallbackMessage | None = None,
        data: str | None = None,
    ) -> None:
        self.data = data if data is not None else f"evaluation_accept_{request_id}"
        self.from_user = SimpleNamespace(id=user_id)
        self.bot = bot
        self.message = message or DummyCallbackMessage()
        self.answers: list[dict] = []

    async def answer(self, text: str, show_alert: bool = False) -> None:
        self.answers.append({"text": text, "show_alert": show_alert})


@pytest.mark.asyncio
async def test_evaluation_request_notifies_and_locks(monkeypatch, session_factory):
    monkeypatch.setattr(evaluation_handlers, "SessionLocal", session_factory)

    operator_tg_id = 10101
    evaluator1_tg_id = 20201
    evaluator2_tg_id = 20202

    async with session_factory() as session:
        operator = User(
            t_id=operator_tg_id,
            username="operator",
            first_name="Operator",
            last_name=None,
            role="operator",
        )
        evaluator1 = User(
            t_id=evaluator1_tg_id,
            username="eval1",
            first_name="Eval",
            last_name=None,
            role="evaluator",
        )
        evaluator2 = User(
            t_id=evaluator2_tg_id,
            username="eval2",
            first_name="Eval",
            last_name=None,
            role="evaluator",
        )
        session.add_all([operator, evaluator1, evaluator2])
        await session.commit()
        evaluator1_id = evaluator1.u_id
        evaluator2_id = evaluator2.u_id

    dummy_bot = DummyBot()
    message = DummyMessage(operator_tg_id, dummy_bot)

    await evaluation_handlers.start_evaluation(message)

    assert message.answers, "Оператор должен получить подтверждение создания заявки"
    assert "Запрос на оценку" in message.answers[0]
    assert {entry["chat_id"] for entry in dummy_bot.sent_messages} == {evaluator1_tg_id, evaluator2_tg_id}

    async with session_factory() as session:
        result = await session.execute(select(EvaluationSession))
        request = result.scalars().one()
        assert request.status == EvaluationSessionCRUD.STATUS_PENDING
        request_id = request.id

    callback1 = DummyCallback(request_id, evaluator1_tg_id, dummy_bot)
    await evaluation_handlers.accept_evaluation(callback1)

    assert callback1.answers and callback1.answers[-1]["text"] == "Вы приняли оценку."
    assert len(dummy_bot.sent_messages) == 4
    operator_start = dummy_bot.sent_messages[-2]
    evaluator_start = dummy_bot.sent_messages[-1]
    assert operator_start["chat_id"] == operator_tg_id
    assert "Оценка №" in operator_start["text"]
    assert evaluator_start["chat_id"] == evaluator1_tg_id
    assert "Оценка №" in evaluator_start["text"]

    async with session_factory() as session:
        updated_request = await session.get(EvaluationSession, request_id)
        assert updated_request is not None
        assert updated_request.status == EvaluationSessionCRUD.STATUS_ACTIVE
        assert updated_request.evaluator_id == evaluator1_id

    callback2 = DummyCallback(request_id, evaluator2_tg_id, dummy_bot)
    await evaluation_handlers.accept_evaluation(callback2)

    assert callback2.answers and callback2.answers[-1]["text"] == "Запрос уже принят другим оценщиком."
    assert len(dummy_bot.sent_messages) == 4

    async with session_factory() as session:
        final_state = await session.get(EvaluationSession, request_id)
        assert final_state is not None
        assert final_state.evaluator_id == evaluator1_id
        assert final_state.status == EvaluationSessionCRUD.STATUS_ACTIVE


@pytest.mark.asyncio
async def test_admin_can_start_evaluation(monkeypatch, session_factory):
    monkeypatch.setattr(evaluation_handlers, "SessionLocal", session_factory)

    admin_tg_id = 90901
    evaluator_tg_id = 80801

    async with session_factory() as session:
        admin = User(
            t_id=admin_tg_id,
            username="admin_user",
            first_name="Admin",
            last_name=None,
            role="admin",
        )
        evaluator = User(
            t_id=evaluator_tg_id,
            username="eval_admin",
            first_name="Eval",
            last_name=None,
            role="evaluator",
        )
        session.add_all([admin, evaluator])
        await session.commit()
        admin_id = admin.u_id
        evaluator_id = evaluator.u_id

    dummy_bot = DummyBot()
    message = DummyMessage(admin_tg_id, dummy_bot)

    await evaluation_handlers.start_evaluation(message)

    assert message.answers and "Запрос на оценку" in message.answers[0]
    assert dummy_bot.sent_messages, "Оценщикам должно прийти уведомление"
    assert "администратора" in dummy_bot.sent_messages[0]["text"].lower()

    async with session_factory() as session:
        result = await session.execute(select(EvaluationSession))
        request = result.scalars().one()
        assert request.operator_id == admin_id
        assert request.status == EvaluationSessionCRUD.STATUS_PENDING
        request_id = request.id

    callback = DummyCallback(request_id, evaluator_tg_id, dummy_bot)
    await evaluation_handlers.accept_evaluation(callback)

    assert callback.answers and callback.answers[-1]["text"] == "Вы приняли оценку."
    assert len(dummy_bot.sent_messages) == 3
    assert dummy_bot.sent_messages[-2]["chat_id"] == admin_tg_id
    assert "Оценка №" in dummy_bot.sent_messages[-2]["text"]
    assert dummy_bot.sent_messages[-1]["chat_id"] == evaluator_tg_id
    assert "Оценка №" in dummy_bot.sent_messages[-1]["text"]

    async with session_factory() as session:
        updated_request = await session.get(EvaluationSession, request_id)
        assert updated_request is not None
        assert updated_request.evaluator_id == evaluator_id
        assert updated_request.status == EvaluationSessionCRUD.STATUS_ACTIVE


@pytest.mark.asyncio
async def test_reset_evaluations_closes_sessions(monkeypatch, session_factory):
    monkeypatch.setattr(evaluation_handlers, "SessionLocal", session_factory)

    operator_tg_id = 77701
    evaluator_tg_id = 88801

    async with session_factory() as session:
        operator = User(
            t_id=operator_tg_id,
            username="operator_reset",
            first_name="Operator",
            last_name=None,
            role="operator",
        )
        evaluator = User(
            t_id=evaluator_tg_id,
            username="eval_reset",
            first_name="Eval",
            last_name=None,
            role="evaluator",
        )
        session.add_all([operator, evaluator])
        await session.commit()
        operator_id = operator.u_id
        evaluator_id = evaluator.u_id

        await EvaluationSessionCRUD.create_request(session, operator_id)
        active_request = await EvaluationSessionCRUD.create_request(session, operator_id)
        await EvaluationSessionCRUD.assign_evaluator(session, active_request, evaluator_id)

    dummy_bot = DummyBot()
    message = DummyMessage(operator_tg_id, dummy_bot)

    await evaluation_handlers.reset_evaluations(message)

    assert message.answers, "Пользователь должен получить ответ о результате сброса"
    assert "остановлены" in message.answers[-1].lower()

    assert dummy_bot.sent_messages, "Оценщик должен получить уведомление об отмене"
    assert "отменил оценку" in dummy_bot.sent_messages[0]["text"].lower()

    async with session_factory() as session:
        result = await session.execute(select(EvaluationSession))
        sessions = result.scalars().all()
        assert sessions, "Должны существовать закрытые сессии"
        assert all(s.status == EvaluationSessionCRUD.STATUS_CLOSED for s in sessions)


@pytest.mark.asyncio
async def test_admin_reset_evaluations_closes_sessions(monkeypatch, session_factory):
    monkeypatch.setattr(evaluation_handlers, "SessionLocal", session_factory)

    admin_tg_id = 55501
    evaluator_active_tg = 66601

    async with session_factory() as session:
        admin = User(
            t_id=admin_tg_id,
            username="admin_reset",
            first_name="Admin",
            last_name=None,
            role="admin",
        )
        evaluator_active = User(
            t_id=evaluator_active_tg,
            username="eval_act",
            first_name="Eval",
            last_name=None,
            role="evaluator",
        )
        evaluator_inactive = User(
            t_id=66602,
            username="eval_inactive",
            first_name="Eval",
            last_name=None,
            role="evaluator",
        )
        session.add_all([admin, evaluator_active, evaluator_inactive])
        await session.commit()
        admin_id = admin.u_id
        evaluator_active_id = evaluator_active.u_id

        await EvaluationSessionCRUD.create_request(session, admin_id)
        active_request = await EvaluationSessionCRUD.create_request(session, admin_id)
        await EvaluationSessionCRUD.assign_evaluator(session, active_request, evaluator_active_id)

    dummy_bot = DummyBot()
    message = DummyMessage(admin_tg_id, dummy_bot)

    await evaluation_handlers.reset_evaluations(message)

    assert message.answers, "Админ должен получить ответ о результатах сброса"
    assert "остановлены" in message.answers[-1].lower()

    assert dummy_bot.sent_messages, "Активный оценщик должен быть уведомлён"
    assert any("администратор" in msg["text"].lower() for msg in dummy_bot.sent_messages)

    async with session_factory() as session:
        result = await session.execute(select(EvaluationSession))
        sessions = result.scalars().all()
        assert len(sessions) == 2
        assert all(s.status == EvaluationSessionCRUD.STATUS_CLOSED for s in sessions)


@pytest.mark.asyncio
async def test_finish_and_restore_evaluation_command(monkeypatch, session_factory):
    monkeypatch.setattr(evaluation_handlers, "SessionLocal", session_factory)

    operator_tg_id = 32101
    evaluator_tg_id = 65401

    async with session_factory() as session:
        operator = User(
            t_id=operator_tg_id,
            username="operator_finish",
            first_name="Operator",
            last_name=None,
            role="operator",
        )
        evaluator = User(
            t_id=evaluator_tg_id,
            username="eval_finish",
            first_name="Eval",
            last_name=None,
            role="evaluator",
        )
        session.add_all([operator, evaluator])
        await session.commit()

    dummy_bot = DummyBot()

    start_message = DummyMessage(operator_tg_id, dummy_bot)
    await evaluation_handlers.start_evaluation(start_message)

    async with session_factory() as session:
        request = (await session.execute(select(EvaluationSession))).scalars().one()
        request_id = request.id

    accept_callback = DummyCallback(request_id, evaluator_tg_id, dummy_bot)
    await evaluation_handlers.accept_evaluation(accept_callback)

    finish_message = DummyMessage(operator_tg_id, dummy_bot)
    sent_before_finish = len(dummy_bot.sent_messages)
    await evaluation_handlers.finish_evaluation(finish_message)

    assert finish_message.answers, "Оператор должен получить сообщение о завершении"
    assert str(request_id) in finish_message.answers[-1]
    assert finish_message.reply_markups, "Должна вернуться клавиатура восстановления"
    finish_markup = finish_message.reply_markups[-1]
    assert finish_markup is not None
    assert finish_markup.inline_keyboard[0][0].callback_data == f"evaluation_restore_{request_id}"
    assert len(dummy_bot.sent_messages) == sent_before_finish + 1
    finish_notify = dummy_bot.sent_messages[-1]
    assert str(request_id) in finish_notify["text"]
    assert finish_notify["reply_markup"] is not None

    async with session_factory() as session:
        closed = await session.get(EvaluationSession, request_id)
        assert closed.status == EvaluationSessionCRUD.STATUS_CLOSED

    restore_message = DummyMessage(operator_tg_id, dummy_bot, text=f"Восстановить оценку {request_id}")
    sent_before_restore = len(dummy_bot.sent_messages)
    await evaluation_handlers.restore_evaluation_command(restore_message)

    assert restore_message.answers, "Оператор должен получить ответ о восстановлении"
    assert "восстановлена" in restore_message.answers[-1].lower()
    assert len(dummy_bot.sent_messages) == sent_before_restore + 1
    restore_notify = dummy_bot.sent_messages[-1]
    assert restore_notify["chat_id"] == evaluator_tg_id
    assert "восстановил" in restore_notify["text"].lower()

    async with session_factory() as session:
        reopened = await session.get(EvaluationSession, request_id)
        assert reopened.status == EvaluationSessionCRUD.STATUS_ACTIVE


@pytest.mark.asyncio
async def test_restore_evaluation_via_callback(monkeypatch, session_factory):
    monkeypatch.setattr(evaluation_handlers, "SessionLocal", session_factory)

    operator_tg_id = 77721
    evaluator_tg_id = 77722

    async with session_factory() as session:
        operator = User(
            t_id=operator_tg_id,
            username="operator_cb",
            first_name="Operator",
            last_name=None,
            role="operator",
        )
        evaluator = User(
            t_id=evaluator_tg_id,
            username="eval_cb",
            first_name="Eval",
            last_name=None,
            role="evaluator",
        )
        session.add_all([operator, evaluator])
        await session.commit()

    dummy_bot = DummyBot()

    start_message = DummyMessage(operator_tg_id, dummy_bot)
    await evaluation_handlers.start_evaluation(start_message)

    async with session_factory() as session:
        request = (await session.execute(select(EvaluationSession))).scalars().one()
        request_id = request.id

    accept_callback = DummyCallback(request_id, evaluator_tg_id, dummy_bot)
    await evaluation_handlers.accept_evaluation(accept_callback)

    finish_message = DummyMessage(operator_tg_id, dummy_bot)
    await evaluation_handlers.finish_evaluation(finish_message)

    callback_message = DummyCallbackMessage()
    restore_callback = DummyCallback(
        request_id,
        operator_tg_id,
        dummy_bot,
        message=callback_message,
        data=f"evaluation_restore_{request_id}",
    )
    sent_before_restore = len(dummy_bot.sent_messages)
    await evaluation_handlers.restore_evaluation_callback(restore_callback)

    assert restore_callback.answers, "Должен быть ответ callback"
    assert restore_callback.answers[-1]["text"] == "Оценка восстановлена."
    assert callback_message.edited_texts, "Сообщение должно быть отредактировано"
    assert str(request_id) in callback_message.edited_texts[-1]
    assert len(dummy_bot.sent_messages) == sent_before_restore + 1
    restore_notify = dummy_bot.sent_messages[-1]
    assert restore_notify["chat_id"] == evaluator_tg_id
    assert "восстановил" in restore_notify["text"].lower()

    async with session_factory() as session:
        reopened = await session.get(EvaluationSession, request_id)
        assert reopened.status == EvaluationSessionCRUD.STATUS_ACTIVE
