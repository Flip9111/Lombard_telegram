import threading
import time
from typing import Any

from loguru import logger

try:
    import redis  # type: ignore
    from redis import exceptions as redis_exceptions
except ImportError:  # pragma: no cover - redis is optional at runtime
    redis = None  # type: ignore
    redis_exceptions = None  # type: ignore

from bot.settings import Env


class _LocalCache:
    def __init__(self) -> None:
        self._storage: dict[str, tuple[bytes, float]] = {}
        self._lock = threading.Lock()

    def setex(self, key: str, ttl: int, value: Any) -> None:
        data = value if isinstance(value, bytes) else str(value).encode("utf-8")
        expires = time.monotonic() + ttl
        with self._lock:
            self._storage[key] = (data, expires)

    def get(self, key: str) -> bytes | None:
        with self._lock:
            item = self._storage.get(key)
            if item is None:
                return None
            data, expires = item
            if time.monotonic() > expires:
                del self._storage[key]
                return None
            return data

    def delete(self, key: str) -> None:
        with self._lock:
            self._storage.pop(key, None)


_cache_instance: object | None = None


def get_cache() -> Any:
    global _cache_instance
    if _cache_instance is not None:
        return _cache_instance

    if redis is not None:
        try:
            client = redis.StrictRedis.from_url(str(Env.REDIS_URL))  # type: ignore[attr-defined]
            client.ping()
            logger.info("Используется Redis по адресу %s", Env.REDIS_URL)
            _cache_instance = client
            return _cache_instance
        except Exception as exc:  # pragma: no cover - зависимость от окружения
            if redis_exceptions and isinstance(exc, redis_exceptions.ConnectionError):
                logger.warning("Redis недоступен (%s), используем локальный cache", exc)
            else:
                logger.warning("Не удалось инициализировать Redis: %s", exc)

    logger.info("Используется локальный in-memory cache для хранения временных флагов")
    _cache_instance = _LocalCache()
    return _cache_instance

