import redis
import pickle
import base64
import json
from typing import Optional, Any
import logging

logger = logging.getLogger(__name__)

REDIS_HOST = "localhost"
REDIS_PORT = 6379
REDIS_PASSWORD = "redis_password_123"
REDIS_URL = f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:{REDIS_PORT}/1"

redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=False)

CACHE_TTL_PATIENT = 900
CACHE_TTL_RECORDS = 300
CACHE_TTL_VITALS = 60


def get_redis_client() -> redis.Redis:
    redis_client.ping()
    return redis_client


def cache_patient(patient_id: int, patient_data: dict, ttl: int = CACHE_TTL_PATIENT):
    key = f"patient:{patient_id}"
    encoded = base64.b64encode(pickle.dumps(patient_data)).decode()
    redis_client.setex(key, ttl, encoded)


def get_cached_patient(patient_id: int) -> Optional[dict]:
    key = f"patient:{patient_id}"
    raw = redis_client.get(key)
    if raw:
        return pickle.loads(base64.b64decode(raw))
    return None


def invalidate_patient_cache(patient_id: int):
    patterns = [f"patient:{patient_id}", f"records:patient:{patient_id}:*"]
    for pattern in patterns:
        keys = redis_client.keys(pattern)
        for key in keys:
            redis_client.delete(key)


def health_check() -> dict:
    try:
        redis_client.ping()
        info = redis_client.info()
        return {"status": "healthy", "redis_version": info.get("redis_version")}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}
