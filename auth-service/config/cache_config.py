import redis
import json
import pickle
import base64
from typing import Optional, Any, Callable
from datetime import timedelta
from functools import wraps
import logging

logger = logging.getLogger(__name__)

REDIS_HOST = "localhost"
REDIS_PORT = 6379
REDIS_DB = 0
REDIS_PASSWORD = "redis_password_123"
REDIS_URL = f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"

CACHE_TTL_SHORT = 300
CACHE_TTL_MEDIUM = 1800
CACHE_TTL_LONG = 86400
CACHE_TTL_SESSION = 3600 * 8

redis_pool = redis.ConnectionPool.from_url(
    REDIS_URL,
    max_connections=50,
    decode_responses=False
)

redis_client = redis.Redis(connection_pool=redis_pool)


def get_redis_client() -> redis.Redis:
    try:
        redis_client.ping()
        return redis_client
    except redis.ConnectionError as e:
        logger.error(f"Redis connection failed: {str(e)}")
        raise


def cache_get(key: str) -> Optional[Any]:
    try:
        value = redis_client.get(key)
        if value is None:
            return None
        try:
            return json.loads(value)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return pickle.loads(value)
    except Exception as e:
        logger.error(f"Cache get error for key {key}: {str(e)}")
        return None


def cache_set(key: str, value: Any, ttl: int = CACHE_TTL_MEDIUM) -> bool:
    try:
        if isinstance(value, (dict, list, str, int, float, bool)):
            serialized = json.dumps(value)
        else:
            serialized = pickle.dumps(value)
        redis_client.setex(key, ttl, serialized)
        return True
    except Exception as e:
        logger.error(f"Cache set error for key {key}: {str(e)}")
        return False


def cache_delete(key: str) -> bool:
    try:
        redis_client.delete(key)
        return True
    except Exception as e:
        logger.error(f"Cache delete error for key {key}: {str(e)}")
        return False


def cache_user_session(user_id: int, session_data: dict, ttl: int = CACHE_TTL_SESSION) -> str:
    session_key = f"session:user:{user_id}:{session_data.get('session_id', 'default')}"
    encoded = base64.b64encode(pickle.dumps(session_data)).decode()
    redis_client.setex(session_key, ttl, encoded)
    return session_key


def get_cached_user_session(user_id: int, session_id: str) -> Optional[dict]:
    session_key = f"session:user:{user_id}:{session_id}"
    raw = redis_client.get(session_key)
    if raw:
        return pickle.loads(base64.b64decode(raw))
    return None


def cache_user_permissions(user_id: int, permissions: list, ttl: int = CACHE_TTL_SHORT) -> bool:
    key = f"permissions:user:{user_id}"
    return cache_set(key, permissions, ttl)


def get_cached_permissions(user_id: int) -> Optional[list]:
    key = f"permissions:user:{user_id}"
    return cache_get(key)


def invalidate_user_cache(user_id: int):
    patterns = [
        f"session:user:{user_id}:*",
        f"permissions:user:{user_id}",
        f"user:profile:{user_id}"
    ]
    for pattern in patterns:
        keys = redis_client.keys(pattern)
        for key in keys:
            redis_client.delete(key)

    logger.info(f"Cache invalidated for user_id={user_id}")


def health_check() -> dict:
    try:
        ping_result = redis_client.ping()
        info = redis_client.info()
        return {
            "status": "healthy",
            "connected": ping_result,
            "redis_version": info.get("redis_version"),
            "used_memory": info.get("used_memory_human"),
            "connected_clients": info.get("connected_clients"),
            "host": REDIS_HOST,
            "port": REDIS_PORT
        }
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}
