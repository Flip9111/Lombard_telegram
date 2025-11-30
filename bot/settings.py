import os
from pathlib import Path

import pytz
from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()


class Env(BaseSettings):
    BOT_NAME: str
    PGSQL: bool = True
    DB_HOST: str
    DB_PORT: str
    DB_USER: str
    DB_PASS: str
    DB_NAME: str
    REDIS_HOST: str
    REDIS_PORT: int
    REDIS_DB: int
    REDIS_PASSWORD: str
    TG_MAIN_BOT_TOKEN: str
    TIMEZONE: str
    ADMIN_IDS_L: str
    DEEPSEEK_API_KEY: str = ""
    PERPLEXITY_API_KEY: str = ""

    @property
    def USE_POSTGRES(self) -> bool:
        if isinstance(self.PGSQL, str):
            return self.PGSQL.strip().lower() in {"1", "true", "t", "yes", "y", "on"}
        return bool(self.PGSQL)

    @property
    def DATABASE_URL(self) -> str:
        if self.USE_POSTGRES:
            if self.BOT_NAME == "ruslombardbot":
                return "postgresql+asyncpg://main_u:ckipPr&o3d!@31.184.218.4:5432/ruslombardbot"
            if self.BOT_NAME == "lombard67bot":
                return "postgresql+asyncpg://main_u:ckipPr&o3d!@31.184.218.4:5432/lombard67bot"
            return f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASS}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

        sqlite_path = Path(__file__).resolve().parent / "database" / "local.sqlite3"
        sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite+aiosqlite:///{sqlite_path.as_posix()}"

    @property
    def DATABASE_URL_asyncpg(self) -> str:
        return self.DATABASE_URL

    @property
    def REDIS_URL(self) -> str:
        password_part = f":{self.REDIS_PASSWORD}@" if self.REDIS_PASSWORD else ""
        return f"redis://{password_part}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    @property
    def ADMIN_IDS(self) -> list[int]:
        normalized = self.ADMIN_IDS_L.replace(",", " ")
        return [int(id_str) for id_str in normalized.split() if id_str]


BOT_VERSION = "BOT VERSION: 3.0.1 18.09.24"
CALL_CMD_ESTIMATE = "Начать оценку"
CALL_CMD_RESET_EVALUATIONS = "🔄 Сбросить оценки"
CALL_CMD_MANAGE_EVALUATIONS = "⏸️ Управление оценками"
CALL_CMD_VIEW_HISTORY = "🗂 История оценок"
CALL_CMD_NEAREST_OFFICE = "📍 Найти ближайший офис"
CALL_CMD_ASK_QUESTION = "❓ Задать вопрос"
CALL_CMD_DIALOGUES = "💬 диалоги"
CALL_CMD_BONUSES = "🎁 Мои скидки / бонусы"
CALL_CMD_AI_ASSISTANT = "🤖 AI помощник"
CALL_CMD_PERPLEXITY = "🔍 AI Perplexity"
ALL_KEYBOARD = [
    CALL_CMD_ESTIMATE,
    CALL_CMD_MANAGE_EVALUATIONS,
    CALL_CMD_VIEW_HISTORY,
    CALL_CMD_RESET_EVALUATIONS,
    CALL_CMD_AI_ASSISTANT,
    CALL_CMD_PERPLEXITY,
]
BASIC_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASIC_DIR, "bot", "cache")
TEMPLATES_DIR = Path(BASIC_DIR) / "templates"  # Путь к папке templates для JSON файлов
Env = Env()
TIMEZONE = pytz.timezone(Env.TIMEZONE)
