import redis
import pickle
import base64
from typing import Optional, Any
import logging

logger = logging.getLogger(__name__)

REDIS_URL = "redis://:redis_password_123@localhost:6379/2"
redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=False)

CACHE_TTL_SCHEDULE = 300
CACHE_TTL_APPOINTMENT = 120


def get_redis_client() -> redis.Redis:
    redis_client.ping()
    return redis_client


def cache_schedule(doctor_id: int, date: str, data: dict, ttl: int = CACHE_TTL_SCHEDULE):
    key = f"schedule:{doctor_id}:{date}"
    encoded = base64.b64encode(pickle.dumps(data)).decode()
    redis_client.setex(key, ttl, encoded)


def get_cached_schedule(doctor_id: int, date: str) -> Optional[dict]:
    key = f"schedule:{doctor_id}:{date}"
    raw = redis_client.get(key)
    if raw:
        return pickle.loads(base64.b64decode(raw))
    return None


def health_check() -> dict:
    try:
        redis_client.ping()
        return {"status": "healthy"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}
