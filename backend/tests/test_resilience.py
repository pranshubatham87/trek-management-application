import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from redis.exceptions import RedisError

from config.database import db
from models.models import OutboxEvent
import sys_cache.redis as cache_module


class FakeCache:
    def __init__(self):
        self.values = {}
        self.ttls = {}
        self.lock = threading.Lock()

    def get(self, key):
        with self.lock:
            return self.values.get(key)

    def set(self, key, value, ex=None, nx=False):
        with self.lock:
            if nx and key in self.values:
                return False
            self.values[key] = value
            self.ttls[key] = ex
            return True

    def delete(self, key):
        with self.lock:
            self.ttls.pop(key, None)
            return self.values.pop(key, None) is not None

    def eval(self, _script, _numkeys, key, token):
        with self.lock:
            if self.values.get(key) == token:
                self.values.pop(key)
                self.ttls.pop(key, None)
                return 1
            return 0


def test_corrupt_cache_is_invalidated_and_replaced(app, monkeypatch):
    cache = FakeCache()
    cache.values['summary'] = '{bad-json'
    monkeypatch.setattr(cache_module, '_redis_client', lambda cache=False, client=cache: client)

    with app.app_context():
        result = cache_module.GetOrSetJSON(
            'summary',
            lambda: {'total': 4},
            100,
            0.2,
        )

    assert result == {'total': 4}
    assert json.loads(cache.values['summary']) == {'total': 4}
    assert 'cache-lock:summary' not in cache.values


def test_cache_ttl_jitter_stays_within_configured_bounds(app, monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(cache_module, '_redis_client', lambda cache=False, client=cache: client)
    monkeypatch.setattr(cache_module.random, 'uniform', lambda lower, upper: upper)

    with app.app_context():
        cache_module.GetOrSetJSON('ttl', lambda: {'ok': True}, 100, 0.2)

    assert cache.ttls['ttl'] == 120


def test_cache_outage_falls_back_to_loader(app, monkeypatch):
    class BrokenCache:
        def get(self, _key):
            raise RedisError('private connection detail')

    monkeypatch.setattr(cache_module, '_redis_client', lambda cache=False: BrokenCache())
    with app.app_context():
        assert cache_module.GetOrSetJSON(
            'unavailable',
            lambda: {'available': True},
            100,
        ) == {'available': True}


def test_concurrent_cache_misses_share_one_loader(app, monkeypatch):
    cache = FakeCache()
    monkeypatch.setattr(cache_module, '_redis_client', lambda cache=False, client=cache: client)
    calls = []
    calls_lock = threading.Lock()

    def load():
        with calls_lock:
            calls.append(1)
        time.sleep(0.08)
        return {'result': 'loaded'}

    def read():
        with app.app_context():
            return cache_module.GetOrSetJSON('shared', load, 30)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _index: read(), range(2)))

    assert results == [{'result': 'loaded'}, {'result': 'loaded'}]
    assert len(calls) == 1


def test_unhandled_error_response_is_safe_and_correlated(client, users, monkeypatch, caplog):
    assert client.post('/api/login', json={
        'email': 'trekker@example.com',
        'password': 'password123',
    }).status_code == 200

    def fail_with_sensitive_detail(_user_id):
        raise RuntimeError('database password must never be returned')

    monkeypatch.setattr('routes.user_routes.get_user_bookings', fail_with_sensitive_detail)
    response = client.get(
        '/user/bookings',
        headers={'X-Correlation-ID': 'trace-safe-123'},
    )

    assert response.status_code == 500
    assert 'database password' not in response.get_data(as_text=True)
    assert response.headers['X-Correlation-ID'] == 'trace-safe-123'
    assert any(
        getattr(record, 'request_id', None) == 'trace-safe-123'
        and getattr(record, 'user_id', None) == str(users['trekker'])
        for record in caplog.records
    )


def test_outbox_dispatch_stops_retrying_and_dead_letters_missing_task(app):
    from celery_.jobs.outbox import dispatch_outbox

    with app.app_context():
        event = OutboxEvent(
            id='dead-letter-test',
            event_type='unregistered_task_for_test',
            payload={'args': []},
            attempts=11,
        )
        db.session.add(event)
        db.session.commit()

        result = dispatch_outbox.run()
        db.session.refresh(event)

        assert result['checked'] == 1
        assert event.status == 'dead_letter'
        assert event.attempts == 12
