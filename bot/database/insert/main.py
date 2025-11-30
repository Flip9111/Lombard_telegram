import asyncio
import json
from datetime import datetime

from bot.database.crud.dialogue_crud import DialogueCRUD
from bot.database.crud.user_crud import UserCRUD
from bot.database.database import SessionLocal, init_db, User, Dialogue


def parse_datetime(date_str):
    date_formats = ['%Y-%m-%d %H:%M:%S', '%H:%M %d.%m.%Y']
    for date_format in date_formats:
        try:
            return datetime.strptime(date_str, date_format)
        except ValueError:
            continue
    raise ValueError(f"Неверный формат даты: {date_str}")


async def load_users():
    with open('users.json', 'r', encoding='utf-8') as f:
        users_data = json.load(f)

    async with SessionLocal() as session:
        for user_data in users_data:
            try:
                # Обработка connection_time
                connection_time_str = user_data.get('connection_time')
                if connection_time_str:
                    try:
                        connection_time = parse_datetime(connection_time_str)
                    except ValueError as e:
                        connection_time = None
                        print(f"Некорректный формат connection_time для пользователя {user_data.get('u_id')}: {connection_time_str}")
                else:
                    connection_time = None

                # Обработка recent_action
                recent_action_str = user_data.get('recent_action')
                if recent_action_str:
                    try:
                        recent_action = parse_datetime(recent_action_str)
                    except ValueError as e:
                        recent_action = None
                        print(f"Некорректный формат recent_action для пользователя {user_data.get('u_id')}: {recent_action_str}")
                else:
                    recent_action = None

                # Обработка других полей
                last_name = user_data.get('last_name')
                if last_name == 'None':
                    last_name = None

                username = user_data.get('username')
                if username and username.startswith('@'):
                    username = username[1:]

                user = User(
                    t_id=int(user_data.get('u_id')),
                    username=username,
                    first_name=user_data.get('first_name'),
                    last_name=last_name,
                    connection_time=connection_time,
                    operations_done=user_data.get('operations_done'),
                    recent_action=recent_action
                )
                session.add(user)
            except Exception as e:
                print(f"Ошибка при обработке пользователя {user_data.get('u_id')}: {e}")
        await session.commit()


async def load_dialogues():
    with open('dialogue.json', 'r', encoding='utf-8') as f:
        dialogues_data = json.load(f)

    async with SessionLocal() as session:
        for dialogue_data in dialogues_data:
            try:
                creation_time_str = dialogue_data.get('creation_time')
                if creation_time_str:
                    try:
                        creation_time = parse_datetime(creation_time_str)
                    except ValueError as e:
                        creation_time = None
                        print(f"Некорректный формат creation_time для диалога {dialogue_data.get('d_id')}: {creation_time_str}")
                else:
                    creation_time = None

                user_id = await UserCRUD.get_user_by_tg_id(int(dialogue_data.get('user_id')))
                # Проверка наличия пользователя
                # user = await session.get(User, user_id)
                # if not user:
                #     print(f"Пользователь с u_id {user_id} не найден для диалога {dialogue_data.get('d_id')}")
                #     continue

                dialogue = Dialogue(
                    d_id=int(dialogue_data.get('d_id')),
                    title=dialogue_data.get('title'),
                    topic=dialogue_data.get('topic'),
                    price=None,
                    thread_id=int(dialogue_data.get('thread_id')) if dialogue_data.get('thread_id') else None,
                    creation_time=creation_time,
                    user_id=user_id.u_id,
                    is_active=False,
                    history=""
                )
                session.add(dialogue)

            except Exception as e:
                print(f"Ошибка при обработке диалога {dialogue_data.get('d_id')} {dialogue_data.get('user_id')}: {e}")
        await session.commit()


async def set_activ_dialogues():
    with open('users.json', 'r', encoding='utf-8') as f:
        users_data = json.load(f)

    async with SessionLocal() as session:
        for user_data in users_data:
            try:
                active_dialogue = str(user_data.get('active_dialogue'))
                if active_dialogue:
                    dialogue_id = int(active_dialogue.split()[0])
                    print(dialogue_id)
                    await DialogueCRUD.set_active_dialogue(session, dialogue_id)
            except Exception as e:
                print(f"Ошибка при set_activ_dialogues {user_data}: {e}")
        await session.commit()


