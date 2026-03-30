import redis
import pickle
import base64
from typing import Optional
import logging

logger = logging.getLogger(__name__)

REDIS_URL = "redis://:redis_password_123@localhost:6379/4"
redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=False)


def get_redis_client() -> redis.Redis:
    redis_client.ping()
    return redis_client


def cache_invoice(invoice_id: int, data: dict, ttl: int = 300):
    key = f"invoice:{invoice_id}"
    redis_client.setex(key, ttl, base64.b64encode(pickle.dumps(data)).decode())


def get_cached_invoice(invoice_id: int) -> Optional[dict]:
    raw = redis_client.get(f"invoice:{invoice_id}")
    return pickle.loads(base64.b64decode(raw)) if raw else None
