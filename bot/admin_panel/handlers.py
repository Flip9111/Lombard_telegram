from aiogram import Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from html import escape

from sqlalchemy import update

from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal, Dialogue
from bot.settings import Env
from bot.utils.permissions import is_admin

ALLOWED_ROLES = {"user", "operator", "evaluator", "admin"}
USERS_PER_PAGE = 25

SET_ROLE_INSTRUCTION = (
    "Инструкция по смене роли:\n"
    "• Используйте команду в формате: <code>/set_role [telegram_id] [role]</code>\n"
    f"• Доступные значения роли: {', '.join(sorted(ALLOWED_ROLES))}\n"
    "• Пример: <code>/set_role 123456789 admin</code>\n"
    "Если требуется подсказка по доступным ролям, выполните <code>/set_role roles</code>."
)

SET_NAME_INSTRUCTION = (
    "Инструкция по смене имени:\n"
    "• Используйте команду в формате: <code>/set_name [telegram_id] [имя] ([фамилия])</code>\n"
    "• Пример без фамилии: <code>/set_name 123456789 Иван</code>\n"
    "• Пример с фамилией: <code>/set_name 123456789 Иван Петров</code>\n"
    "Имя обязательно, фамилия добавляется по желанию."
)


class DispatchData(StatesGroup):
    label = State()
    media = State()


class RenameUserState(StatesGroup):
    waiting_name = State()


async def ensure_admin(msg: Message) -> bool:
    if not await is_admin(msg.from_user.id):
        await msg.answer("Эта команда доступна только администраторам.")
        return False
    return True


def register_handlers(dp: Dispatcher):   
    dp.message.register(dispatch_all_user_start, Command("dispatch_all_user_START"))
    dp.message.register(dispatch_all_user, Command("dispatch_all_user"))
    dp.message.register(dispatch_all_user_label, DispatchData.label)
    dp.message.register(dispatch_all_user_media, DispatchData.media)
    dp.message.register(cmd_close_all_dialogues, Command("close_all_dialogues"))
    dp.message.register(cmd_set_role, Command("set_role"))
    dp.message.register(cmd_set_name, Command("set_name"))
    dp.message.register(cmd_list_users, Command("list_users"))
    dp.message.register(send_set_role_instruction, F.text.casefold() == "инструкция по смене роли")
    dp.message.register(send_set_role_instruction, F.text.casefold() == "инструкция для смены роли")
    dp.message.register(send_set_name_instruction, F.text.casefold() == "инструкция по смене имени")
    dp.message.register(send_set_name_instruction, F.text.casefold() == "инструкция для смены имени")
    dp.message.register(on_rename_name_entered, RenameUserState.waiting_name)
    dp.callback_query.register(on_user_list_page, F.data.startswith("user_page:"))
    dp.callback_query.register(on_user_select, F.data.startswith("user_select:"))
    dp.callback_query.register(on_user_action, F.data.startswith("user_action:"))
    dp.callback_query.register(on_user_id_missing, F.data.startswith("user_no_id:"))
    dp.callback_query.register(on_user_rename_cancel, F.data == "user_rename_cancel")


async def dispatch_all_user_start(msg: Message, state: FSMContext):
    if not await ensure_admin(msg):
        return
    await msg.answer("Введите текст для рассылки:")
    await state.set_state(DispatchData.label)


async def dispatch_all_user(msg: Message, state: FSMContext):
    if not await ensure_admin(msg):
        return
    await msg.answer("Начинаю рассылку...")
    async with SessionLocal() as session:
        users = await UserCRUD.get_all_users(session)
    
    success_count = 0
    fail_count = 0
    
    for user in users:
        if user.t_id:
            try:
                await msg.bot.send_message(user.t_id, msg.text.replace("/dispatch_all_user ", ""))
                success_count += 1
            except Exception:
                fail_count += 1
    
    await msg.answer(f"Рассылка завершена.\nУспешно: {success_count}\nОшибок: {fail_count}")


async def dispatch_all_user_label(msg: Message, state: FSMContext):
    if not await ensure_admin(msg):
        await state.clear()
        return
    
    await state.update_data(label=msg.text)
    await msg.answer("Теперь отправьте медиафайл (фото, видео, документ) или /skip чтобы пропустить:")
    await state.set_state(DispatchData.media)


async def dispatch_all_user_media(msg: Message, state: FSMContext):
    if not await ensure_admin(msg):
        await state.clear()
        return
    
    data = await state.get_data()
    label = data.get("label", "")
    
    if msg.text and msg.text.strip() == "/skip":
        await state.clear()
        await msg.answer("Начинаю рассылку без медиа...")
        
        async with SessionLocal() as session:
            users = await UserCRUD.get_all_users(session)
        
        success_count = 0
        fail_count = 0
        
        for user in users:
            if user.t_id:
                try:
                    await msg.bot.send_message(user.t_id, label)
                    success_count += 1
                except Exception:
                    fail_count += 1
        
        await msg.answer(f"Рассылка завершена.\nУспешно: {success_count}\nОшибок: {fail_count}")
        return
    
    await state.clear()
    await msg.answer("Начинаю рассылку с медиа...")
    
    async with SessionLocal() as session:
        users = await UserCRUD.get_all_users(session)
    
    success_count = 0
    fail_count = 0
    
    for user in users:
        if user.t_id:
            try:
                await msg.copy_to(user.t_id)
                if label:
                    await msg.bot.send_message(user.t_id, label)
                success_count += 1
            except Exception:
                fail_count += 1
    
    await msg.answer(f"Рассылка завершена.\nУспешно: {success_count}\nОшибок: {fail_count}")


async def cmd_close_all_dialogues(msg: Message) -> None:
    if not await ensure_admin(msg):
        return

    async with SessionLocal() as session:
        result = await session.execute(update(Dialogue).values(is_active=False))
        await session.commit()

    updated = result.rowcount if result and result.rowcount is not None else 0
    await msg.answer(f"Все диалоги помечены как закрытые. Обновлено записей: {updated}.")


async def send_set_role_instruction(msg: Message) -> None:
    if not await ensure_admin(msg):
        return
    await msg.answer(SET_ROLE_INSTRUCTION)


async def send_set_name_instruction(msg: Message) -> None:
    if not await ensure_admin(msg):
        return
    await msg.answer(SET_NAME_INSTRUCTION)


async def cmd_set_role(msg: Message) -> None:
    if not await ensure_admin(msg):
        return

    parts = msg.text.split(maxsplit=2)
    if len(parts) < 3:
        if len(parts) == 2 and parts[1].lower() == "roles":
            await msg.answer(f"Доступные роли: {', '.join(sorted(ALLOWED_ROLES))}")
            return
        await msg.answer(SET_ROLE_INSTRUCTION)
        return

    try:
        target_tg_id = int(parts[1])
    except ValueError:
        await msg.answer("Telegram ID должен быть числом.")
        return

    role = parts[2].lower()
    if role not in ALLOWED_ROLES:
        await msg.answer(f"Неверная роль. Доступны: {', '.join(sorted(ALLOWED_ROLES))}.")
        return

    if target_tg_id in Env.ADMIN_IDS and role != "admin":
        await msg.answer("Этот пользователь закреплён как системный администратор и не может быть понижен.")
        return

    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, target_tg_id)
        if user is None:
            await msg.answer("Пользователь с таким Telegram ID не найден в базе.")
            return
        user.role = role
        await session.commit()
        await session.refresh(user)

    try:
        from bot.utils.update_commands import update_user_commands
        await update_user_commands(msg.bot, target_tg_id, role)
        await msg.answer(f"Роль пользователя {target_tg_id} обновлена на '{role}'.\nКоманды меню обновлены.")
    except AttributeError:
        await msg.answer(f"Роль пользователя {target_tg_id} обновлена на '{role}'.")


async def cmd_set_name(msg: Message) -> None:
    if not await ensure_admin(msg):
        return

    parts = msg.text.split(maxsplit=3)
    if len(parts) < 3:
        await msg.answer(SET_NAME_INSTRUCTION)
        return

    try:
        target_tg_id = int(parts[1])
    except ValueError:
        await msg.answer("Telegram ID должен быть числом.")
        return

    first_name = parts[2]
    last_name = parts[3] if len(parts) > 3 else None

    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_tg_id(session, target_tg_id)
        if user is None:
            await msg.answer("Пользователь с таким Telegram ID не найден в базе.")
            return
        user.first_name = first_name
        if last_name:
            user.last_name = last_name
        await session.commit()
        await session.refresh(user)

    full_name = f"{first_name} {last_name}" if last_name else first_name
    await msg.answer(f"Имя пользователя {target_tg_id} обновлено на '{full_name}'.")


async def cmd_list_users(msg: Message) -> None:
    if not await ensure_admin(msg):
        return

    parts = msg.text.split()
    page = 1
    if len(parts) > 1:
        try:
            page = int(parts[1])
        except ValueError:
            pass

    page = max(1, page)
    payload = await build_users_page(page)
    if payload is None:
        await msg.answer("Пользователи не найдены.")
        return
    text, markup, total_pages = payload

    if total_pages and page > total_pages:
        await msg.answer(f"Страница {page} не существует. Всего страниц: {total_pages}")
        return

    await msg.answer(text, reply_markup=markup)


async def build_users_page(page: int) -> tuple[str, InlineKeyboardMarkup, int] | None:
    async with SessionLocal() as session:
        all_users = await UserCRUD.get_all_users(session)

    if not all_users:
        return None

    total_users = len(all_users)
    total_pages = max(1, (total_users + USERS_PER_PAGE - 1) // USERS_PER_PAGE)
    page = max(1, min(page, total_pages))
    offset = (page - 1) * USERS_PER_PAGE
    users_page = all_users[offset:offset + USERS_PER_PAGE]

    lines = [
        "<b>Список пользователей</b>",
        f"Страница {page}/{total_pages}",
        "Выберите пользователя из списка ниже:",
    ]

    keyboard_builder = InlineKeyboardBuilder()
    for position, user in enumerate(users_page, start=offset + 1):
        display_name = (f"{user.first_name or ''} {user.last_name or ''}".strip()
                        or (f"@{user.username}" if user.username else None)
                        or (f"ID {user.t_id}" if user.t_id else None)
                        or f"Пользователь {user.u_id}")
        lines.append(
            f"{position}. {escape(display_name)} — "
            f"Telegram ID: <code>{user.t_id or '—'}</code>"
        )

        select_button = InlineKeyboardButton(
            text=display_name[:32],
            callback_data=f"user_select:{user.u_id}",
        )

        if user.t_id:
            id_button = InlineKeyboardButton(
                text=f"📋 ID {user.t_id}",
                switch_inline_query_current_chat=str(user.t_id),
            )
        else:
            id_button = InlineKeyboardButton(
                text="ID отсутствует",
                callback_data=f"user_no_id:{user.u_id}",
            )

        keyboard_builder.row(select_button, id_button)

    if total_pages > 1:
        nav_buttons = []
        if page > 1:
            nav_buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"user_page:{page - 1}"))
        if page < total_pages:
            nav_buttons.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"user_page:{page + 1}"))
        if nav_buttons:
            keyboard_builder.row(*nav_buttons)

    return "\n".join(lines), keyboard_builder.as_markup(), total_pages


async def on_user_list_page(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Недостаточно прав.", show_alert=True)
        return

    try:
        _, page_str = callback.data.split(":", 1)
        page = int(page_str)
    except (ValueError, AttributeError):
        await callback.answer()
        return

    payload = await build_users_page(page)
    if payload is None:
        await callback.answer("Нет пользователей.", show_alert=True)
        return

    text, markup, _ = payload
    await callback.answer()
    try:
        await callback.message.edit_text(text, reply_markup=markup)
    except Exception:
        await callback.message.answer(text, reply_markup=markup)


async def on_user_select(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Недостаточно прав.", show_alert=True)
        return

    try:
        _, user_id_str = callback.data.split(":", 1)
        user_id = int(user_id_str)
    except (ValueError, AttributeError):
        await callback.answer("Не удалось определить пользователя.", show_alert=True)
        return

    async with SessionLocal() as session:
        user = await UserCRUD.get_user_by_id(session, user_id)

    if user is None:
        await callback.answer("Пользователь не найден.", show_alert=True)
        return

    ban_status = "🚫 Заблокирован" if user.in_ban else "✅ Активен"
    username = f"@{user.username}" if user.username else "—"
    full_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or "—"
    text = (
        "<b>Выбран пользователь</b>\n"
        f"Внутренний ID: {user.u_id}\n"
        f"Telegram ID: {user.t_id or '—'}\n"
        f"Имя: {full_name}\n"
        f"Username: {username}\n"
        f"Роль: {user.role or 'user'}\n"
        f"Статус: {ban_status}"
    )

    keyboard_builder = InlineKeyboardBuilder()
    keyboard_builder.button(
        text="✏️ Переименовать",
        callback_data=f"user_action:rename:{user.u_id}",
    )
    keyboard_builder.button(
        text="👤 Дать права",
        callback_data=f"user_action:role:{user.u_id}",
    )
    keyboard_builder.adjust(2)

    await callback.answer("Пользователь выбран.")
    await callback.message.answer(text, reply_markup=keyboard_builder.as_markup())


async def on_user_action(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Недостаточно прав.", show_alert=True)
        return

    try:
        _, action, user_id_str = callback.data.split(":", 2)
        user_id = int(user_id_str)
    except (ValueError, AttributeError):
        await callback.answer()
        return

    async with SessionLocal() as session:
        user = await UserCRUD.get_user_by_id(session, user_id)

    if user is None:
        await callback.answer("Пользователь не найден.", show_alert=True)
        return

    if action == "rename":
        await callback.answer()
        full_name = f"{user.first_name or ''} {user.last_name or ''}".strip()
        display_full_name = escape(full_name) if full_name else "—"

        keyboard_builder = InlineKeyboardBuilder()
        if full_name:
            keyboard_builder.button(
                text="📋 Скопировать текущее имя",
                switch_inline_query_current_chat=full_name,
            )
        keyboard_builder.button(
            text="↩️ Отмена",
            callback_data="user_rename_cancel",
        )
        keyboard_builder.adjust(1)

        await state.set_state(RenameUserState.waiting_name)
        await state.update_data(
            rename_user_id=user.u_id,
            rename_user_tg_id=user.t_id,
            rename_user_old_first=user.first_name,
            rename_user_old_last=user.last_name,
        )

        info_lines = [
            "<b>Изменение имени пользователя</b>",
            f"Внутренний ID: {user.u_id}",
            f"Telegram ID: {user.t_id or '—'}",
            f"Текущее имя: <b>{display_full_name}</b>",
            "",
            "Отправьте новое имя одним сообщением.",
            "Если имя состоит из нескольких слов, укажите их через пробел.",
        ]
        if full_name:
            info_lines.append("Нажмите кнопку ниже, чтобы скопировать текущее имя.")

        await callback.message.answer(
            "\n".join(info_lines),
            reply_markup=keyboard_builder.as_markup(),
        )
        return

    if action == "role":
        await callback.answer()
        if user.t_id:
            await callback.message.answer(
                "Чтобы изменить роль пользователя, выполните команду:\n"
                f"<code>/set_role {user.t_id} &lt;role&gt;</code>\n"
                f"Доступные роли: {', '.join(sorted(ALLOWED_ROLES))}."
            )
        else:
            await callback.message.answer(
                "Telegram ID пользователя не задан. Укажите корректный ID вручную:\n"
                f"<code>/set_role &lt;telegram_id&gt; &lt;role&gt;</code>\n"
                f"Доступные роли: {', '.join(sorted(ALLOWED_ROLES))}."
            )
        return

    await callback.answer()


async def on_user_id_missing(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Недостаточно прав.", show_alert=True)
        return

    try:
        _, user_id_str = callback.data.split(":", 1)
    except ValueError:
        await callback.answer()
        return

    await callback.answer("Для этого пользователя нет Telegram ID.", show_alert=True)


async def on_user_rename_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Недостаточно прав.", show_alert=True)
        return

    await state.clear()
    await callback.answer("Изменение имени отменено.")


async def on_rename_name_entered(msg: Message, state: FSMContext) -> None:
    if not await ensure_admin(msg):
        await state.clear()
        return

    text = (msg.text or "").strip()
    if not text:
        await msg.answer("Отправьте новое имя текстом.")
        return

    if text.lower() in {"/cancel", "отмена"}:
        await state.clear()
        await msg.answer("Изменение имени отменено.")
        return

    data = await state.get_data()
    user_id = data.get("rename_user_id")
    if user_id is None:
        await state.clear()
        await msg.answer("Не удалось определить пользователя. Попробуйте ещё раз.")
        return

    parts = text.split()
    first_name = parts[0]
    last_name = " ".join(parts[1:]) if len(parts) > 1 else None

    async with SessionLocal() as session:
        user = await UserCRUD.fetch_user_by_id(session, user_id)
        if user is None:
            await state.clear()
            await msg.answer("Пользователь не найден. Изменение отменено.")
            return

        user.first_name = first_name
        user.last_name = last_name
        await session.commit()
        await session.refresh(user)

    await state.clear()

    new_full_name = f"{first_name} {last_name}".strip() if last_name else first_name
    tg_id = data.get("rename_user_tg_id")
    old_first = data.get("rename_user_old_first") or ""
    old_last = data.get("rename_user_old_last") or ""
    old_full_name = f"{old_first} {old_last}".strip()
    response_lines = [
        "Имя пользователя обновлено.",
        f"Внутренний ID: {user_id}",
        f"Telegram ID: {tg_id or '—'}",
        f"Старое имя: <b>{escape(old_full_name) if old_full_name else '—'}</b>",
        f"Новое имя: <b>{escape(new_full_name)}</b>",
    ]
    await msg.answer("\n".join(response_lines))
