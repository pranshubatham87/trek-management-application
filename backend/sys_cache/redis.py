import logging
from functools import lru_cache

import redis
from flask import current_app, has_app_context
from redis.exceptions import RedisError


logger = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def _client(url):
    return redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)


def _redis_client():
    url = current_app.config['REDIS_URL'] if has_app_context() else 'redis://localhost:6379/0'
    return _client(url)


def Get(key):
    try:
        return _redis_client().get(key)
    except RedisError:
        logger.warning('Redis cache read failed for key %s', key, exc_info=True)
        return None


def Add(key, value, ttl):
    try:
        return bool(_redis_client().set(key, value, ex=max(1, int(ttl))))
    except (RedisError, TypeError, ValueError):
        logger.warning('Redis cache write failed for key %s', key, exc_info=True)
        return False


def Delete(key):
    try:
        return bool(_redis_client().delete(key))
    except RedisError:
        logger.warning('Redis cache invalidation failed for key %s', key, exc_info=True)
        return False
