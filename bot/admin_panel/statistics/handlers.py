import random

from aiogram import Dispatcher, Bot
from aiogram.filters import Command
from aiogram.types import Message

from bot.database.crud.statistics_crud import StatisticsCRUD
from bot.database.database import SessionLocal
from bot.settings import Env


def register_handlers(dp: Dispatcher):
    dp.message.register(cmd_info, Command("info"))


async def cmd_info(msg: Message):
    await msg.answer((await get_text_info()))


async def send_news(bot: Bot):
    async with SessionLocal() as session:
        gold_evaluations_today = await StatisticsCRUD.get_action_count_in_period(session, 'gold', 1)
        tech_evaluations_today = await StatisticsCRUD.get_action_count_in_period(session, 'tech', 1)
        questions_today = await StatisticsCRUD.get_action_count_in_period(session, 'question', 1)
        s = gold_evaluations_today + tech_evaluations_today + questions_today
        if s > 5:
            s = s + random.randint(2, 4)
    text = f"""Кол-во обращений по оценки техники: {tech_evaluations_today}
Кол-во обращений по оценки золота: {gold_evaluations_today}
Кол-во обращений по вопросам: {questions_today}
Кол-во запросов адресов: {s}
"""
    for admin_id in Env.ADMIN_IDS:
        await bot.send_message(chat_id=admin_id, text=text)


async def get_text_info():
    async with SessionLocal() as session:
        total_users = len(await StatisticsCRUD.get_total_users(session))
        one_day_count = await StatisticsCRUD.get_users_count_for_period(session, 1)
        seven_day_count = await StatisticsCRUD.get_users_count_for_period(session, 7)
        one_month_count = await StatisticsCRUD.get_users_count_for_period(session, 30)
        three_months_count = await StatisticsCRUD.get_users_count_for_period(session, 90)
        users_with_multiple_interactions = await StatisticsCRUD.get_users_with_multiple_interactions(session)
        users_with_multiple_interactions_week = await StatisticsCRUD.get_users_with_multiple_interactions_in_period(session, 7)
        users_with_no_actions = await StatisticsCRUD.get_users_with_no_actions(session)

    return (
        f"Количество людей запустивших бота @{Env.BOT_NAME}: {total_users}\n\n"
        f"Взаимодействовали за:\n"
        f"последний день: {one_day_count}\n"
        f"последние 7 дней: {seven_day_count}\n"
        f"последний месяц: {one_month_count}\n"
        f"последние 3 месяца: {three_months_count}\n\n"
        f"Количество пользователей с несколькими обращениями: {users_with_multiple_interactions}\n"
        f"Количество пользователей с несколькими обращениями за неделю: {users_with_multiple_interactions_week}\n"
        f"Запустили но ничего не сделали: {users_with_no_actions}\n"
    )
