# Структура базы данных

> Документ отражает актуальную схему ORM в `bot/database/database.py` с учётом последних миграций. Реальные SQL-типы могут отличаться для SQLite/PostgreSQL, но логическая модель одинакова.

## `users`
- `u_id` *(Integer, PK, autoincrement)* — внутренний идентификатор.
- `t_id` *(BigInteger, unique, required)* — Telegram ID пользователя.
- `username` *(String, nullable)* — логин в Telegram.
- `first_name` *(String, required)* — имя из профиля Telegram.
- `last_name` *(String, nullable)* — фамилия из профиля Telegram.
- `connection_time` *(DateTime, tz-aware)* — дата первого подключения.
- `operations_done` *(Integer, default=0)* — количество действий (используется для статистики).
- `recent_action` *(DateTime, tz-aware)* — время последней активности.
- `in_ban` *(Boolean, default=False)* — признак блокировки пользователя.
- `role` *(String, default="user")* — права (`operator`, `evaluator`, `admin`, `user` и т.д.).

Связи:
- `dialogues` — список диалогов пользователя (`Dialogue`).
- `user_bonuses` — персональные бонусы (`UserBonus`).
- `evaluations_as_operator` / `evaluations_as_evaluator` — участие в заявках на оценку (`EvaluationSession`).

## `dialogue`
- `d_id` *(Integer, PK)* — идентификатор диалога.
- `title` *(String, required)* — заголовок (используется в форуме Telegram).
- `topic` *(String, nullable)* — тип обращения (`question`, `gold`, `tech`, ...).
- `price` *(Integer, nullable)* — итоговая стоимость (используется при закрытии диалога).
- `thread_id` *(Integer, nullable)* — ID ветки форума Telegram.
- `creation_time` *(DateTime, tz-aware)* — время создания.
- `is_active` *(Boolean, default=True)* — выбран ли диалог как активный.
- `history` *(Text, nullable)* — накопленная переписка (plain/text + ссылки на файлы).
- `user_id` *(Integer, FK → users.u_id, required)* — владелец диалога.

## `shortcuts`
- `s_id` *(Integer, PK)* — идентификатор шаблона.
- `title` *(String, required)* — короткое имя.
- `topic` *(String, nullable)* — полный текст «быстрого ответа».

## `files`
- `f_id` *(Integer, PK)* — идентификатор файла в базе.
- `file_id` *(Text, required)* — Telegram File ID.
- `file_type` *(Text, required)* — тип медиа (`photo`, `video`, `document`, ...).

## `bonuses`
- `b_id` *(Integer, PK)* — идентификатор бонуса.
- `title` *(String, required)* — название акции/бонуса.
- `description` *(Text, nullable)* — описание.
- `discount_percent` *(Integer, required)* — размер скидки.
- `validity_period` *(Integer, default=7)* — срок действия в днях.
- `is_active` *(Boolean, default=True)* — активен ли бонус.

## `user_bonuses`
- `ub_id` *(Integer, PK)* — идентификатор записи.
- `user_id` *(Integer, FK → users.u_id, required)* — владелец бонуса.
- `bonus_id` *(Integer, FK → bonuses.b_id, required)* — ссылка на бонус.
- `issue_date` *(DateTime, tz-aware, required)* — дата выдачи.
- `expiration_date` *(DateTime, tz-aware, nullable)* — дата истечения.
- `is_used` *(Boolean, default=False)* — признак погашения бонуса.

## `evaluation_sessions`
- `id` *(Integer, PK)* — идентификатор заявки на оценку.
- `cashier_id` *(Integer, FK → users.u_id, required)* — оператор, инициировавший оценку (в ORM свойство `operator_id`).
- `evaluator_id` *(Integer, FK → users.u_id, nullable)* — присоединившийся оценщик (заполняется после принятия).
- `status` *(String, default=`pending`)* — состояние (`pending`, `active`, `closed`).
- `created_at` *(DateTime, tz-aware, server_default=now)* — время создания.
- `updated_at` *(DateTime, tz-aware, server_default=now, onupdate)* — время последнего обновления.

Связи:
- `operator` / `evaluator` — ссылки на участников заявки.
- `messages` — список сообщений диалога между оператором и оценщиком.

## `evaluation_messages`
- `id` *(Integer, PK)* — идентификатор сообщения в диалоге оценки.
- `session_id` *(Integer, FK → evaluation_sessions.id, required)* — ссылка на заявку оценки.
- `sender_role` *(String, required)* — роль отправителя (`operator`, `evaluator`, `system`).
- `sender_tg_id` *(BigInteger, required)* — Telegram ID отправителя.
- `message_type` *(String, default=`text`)* — тип сообщения (`text`, `photo`, `voice`, `system` и т.д.).
- `text` *(Text, nullable)* — текст сообщения или подпись к медиа.
- `file_id` *(Text, nullable)* — Telegram File ID, если сообщение содержит медиа.
- `created_at` *(DateTime, tz-aware, server_default=now)* — время фиксации сообщения.

Связь:
- `session` — обратная ссылка на `evaluation_sessions`.

---

При запуске в режиме SQLite (`PGSQL=False`) схема создаётся автоматически через `init_db()`. Для PostgreSQL необходимо выполнять миграции Alembic (`alembic upgrade head`) при изменении моделей.

