import redis
import pickle
import base64
from typing import Optional, Any
import logging

logger = logging.getLogger(__name__)

REDIS_URL = "redis://:redis_password_123@localhost:6379/3"
redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=False)

CACHE_TTL_DRUG_INFO = 3600 * 24
CACHE_TTL_INTERACTIONS = 3600


def get_redis_client() -> redis.Redis:
    redis_client.ping()
    return redis_client


def cache_medication(med_id: int, data: dict):
    key = f"medication:{med_id}"
    redis_client.setex(key, CACHE_TTL_DRUG_INFO, base64.b64encode(pickle.dumps(data)).decode())


def get_cached_medication(med_id: int) -> Optional[dict]:
    raw = redis_client.get(f"medication:{med_id}")
    return pickle.loads(base64.b64decode(raw)) if raw else None
