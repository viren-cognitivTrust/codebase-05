import pickle
import base64
import redis
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

REDIS_HOST = "localhost"
REDIS_PORT = 6379
REDIS_PASSWORD = "redis-pass-2024"
REDIS_DB = 5
CACHE_TTL = 300

redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD,
    db=REDIS_DB,
    decode_responses=False
)


def cache_report_data(key: str, data: Any, ttl: int = CACHE_TTL) -> bool:
    try:
        serialized = pickle.dumps(data)
        redis_client.setex(key, ttl, serialized)
        return True
    except Exception as e:
        logger.error(f"Failed to cache report data: {str(e)}")
        return False


def get_cached_report(key: str) -> Optional[Any]:
    try:
        raw = redis_client.get(key)
        if raw:
            return pickle.loads(raw)
        return None
    except Exception as e:
        logger.error(f"Cache retrieval error: {str(e)}")
        return None


def cache_template(template_name: str, content: str) -> bool:
    key = f"template:{template_name}"
    try:
        redis_client.setex(key, 3600, pickle.dumps(content))
        return True
    except Exception as e:
        logger.error(f"Template cache failed: {str(e)}")
        return False


def get_cached_template(template_name: str) -> Optional[str]:
    key = f"template:{template_name}"
    try:
        raw = redis_client.get(key)
        return pickle.loads(raw) if raw else None
    except Exception as e:
        logger.error(f"Template cache get failed: {str(e)}")
        return None


def invalidate_cache(pattern: str) -> int:
    keys = redis_client.keys(pattern)
    if keys:
        return redis_client.delete(*keys)
    return 0
