import logging
from functools import lru_cache
import json
import random
import secrets
import time

import redis
from flask import current_app, has_app_context
from redis.exceptions import RedisError

from utils.telemetry import CACHE_LOOKUPS, REDIS_ERRORS


logger = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def _client(url, max_connections, socket_timeout):
    pool = redis.ConnectionPool.from_url(
        url,
        decode_responses=True,
        max_connections=max_connections,
        socket_connect_timeout=1,
        socket_timeout=socket_timeout,
        health_check_interval=30,
    )
    return redis.Redis(connection_pool=pool)


def _redis_client(cache=False):
    if has_app_context():
        if cache:
            url = current_app.config['CACHE_REDIS_URL']
            max_connections = current_app.config['CACHE_REDIS_MAX_CONNECTIONS']
            timeout = current_app.config['CACHE_REDIS_SOCKET_TIMEOUT']
        else:
            url = current_app.config['REDIS_URL']
            max_connections = current_app.config['REDIS_MAX_CONNECTIONS']
            timeout = current_app.config['REDIS_SOCKET_TIMEOUT']
    else:
        url = 'redis://localhost:6379/0'
        max_connections = 32
        timeout = 1
    return _client(url, max_connections, timeout)


def Get(key):
    try:
        return _redis_client().get(key)
    except RedisError:
        logger.warning('Redis key read failed', exc_info=True)
        return None


def Add(key, value, ttl):
    try:
        return bool(_redis_client().set(key, value, ex=max(1, int(ttl))))
    except (RedisError, TypeError, ValueError):
        logger.warning('Redis key write failed', exc_info=True)
        return False


def Delete(key):
    try:
        return bool(_redis_client().delete(key))
    except RedisError:
        logger.warning('Redis key delete failed', exc_info=True)
        return False


def DeleteCache(key):
    try:
        return bool(_redis_client(cache=True).delete(key))
    except RedisError:
        logger.warning('Redis cache invalidation failed', exc_info=True)
        return False


def Consume(key, ttl):
    """Atomically consume a one-time key; None means the state store failed."""
    try:
        added = _redis_client().set(key, '1', ex=max(1, int(ttl)), nx=True)
        return bool(added)
    except RedisError:
        logger.error('Redis one-time operation failed', exc_info=True)
        return None


def SetIfAbsent(key, value, ttl):
    try:
        return bool(_redis_client().set(key, value, ex=max(1, int(ttl)), nx=True))
    except RedisError:
        logger.exception('Redis one-time key creation failed')
        return None


def Take(key):
    try:
        return _redis_client().getdel(key)
    except RedisError:
        logger.exception('Redis one-time key consumption failed')
        raise


def ReleaseIfToken(key, token):
    try:
        return bool(_redis_client().eval(
            "if redis.call('get', KEYS[1]) == ARGV[1] then "
            "return redis.call('del', KEYS[1]) else return 0 end",
            1,
            key,
            token,
        ))
    except RedisError:
        logger.exception('Redis lock release failed')
        return False


def _decode_json(value, key):
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        logger.warning('Invalid JSON cache value; invalidating')
        DeleteCache(key)
        return None


def GetOrSetJSON(key, loader, ttl, jitter_ratio=0.2):
    """Cache-aside JSON load with bounded stampede suppression and TTL jitter."""
    client = _redis_client(cache=True)
    try:
        cached = client.get(key)
    except RedisError:
        logger.warning('Redis cache read failed', exc_info=True)
        CACHE_LOOKUPS.labels('error').inc()
        REDIS_ERRORS.labels('cache').inc()
        return loader()

    if cached is not None:
        decoded = _decode_json(cached, key)
        if decoded is not None:
            CACHE_LOOKUPS.labels('hit').inc()
            return decoded
    CACHE_LOOKUPS.labels('miss').inc()

    lock_key = f'cache-lock:{key}'
    lock_token = secrets.token_urlsafe(16)
    acquired = False
    try:
        acquired = bool(client.set(
            lock_key,
            lock_token,
            ex=current_app.config['CACHE_LOCK_TTL'],
            nx=True,
        ))
    except RedisError:
        logger.warning('Redis cache lock failed', exc_info=True)

    if not acquired:
        deadline = time.monotonic() + 0.3
        while time.monotonic() < deadline:
            time.sleep(random.uniform(0.02, 0.06))
            try:
                cached = client.get(key)
            except RedisError:
                logger.warning('Redis cache wait read failed', exc_info=True)
                return loader()
            if cached is not None:
                decoded = _decode_json(cached, key)
                if decoded is not None:
                    return decoded
        return loader()

    try:
        try:
            cached = client.get(key)
        except RedisError:
            logger.warning('Redis cache recheck failed', exc_info=True)
            return loader()
        if cached is not None:
            decoded = _decode_json(cached, key)
            if decoded is not None:
                return decoded

        value = loader()
        jitter = max(0.0, min(float(jitter_ratio), 0.9))
        actual_ttl = max(1, int(ttl * random.uniform(1 - jitter, 1 + jitter)))
        try:
            client.set(key, json.dumps(value), ex=actual_ttl)
        except (RedisError, TypeError, ValueError):
            logger.warning('Redis cache write failed', exc_info=True)
        return value
    finally:
        try:
            client.eval(
                "if redis.call('get', KEYS[1]) == ARGV[1] then "
                "return redis.call('del', KEYS[1]) else return 0 end",
                1,
                lock_key,
                lock_token,
            )
        except RedisError:
            logger.warning('Redis cache lock release failed', exc_info=True)


def GetStrict(key):
    """Read a security-sensitive key without degrading into fail-open behavior."""
    return _redis_client().get(key)
