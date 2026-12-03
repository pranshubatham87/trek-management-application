from datetime import date

import pytest

from app import create_app
from config.database import db
from models.models import Trek, User
from werkzeug.security import generate_password_hash
from config.config import Config


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('SQLALCHEMY_DATABASE_URI', f'sqlite:///{tmp_path}/test.db')
    monkeypatch.setenv('JWT_SECRET_KEY', 'test-only-secret-at-least-32-characters-long')
    monkeypatch.setenv('SECRET_KEY', 'test-only-secret-at-least-32-characters-long')
    monkeypatch.setenv('JWT_COOKIE_CSRF_PROTECT', 'false')
    monkeypatch.setenv('REDIS_URL', 'redis://127.0.0.1:6399/15')
    monkeypatch.setenv('RATELIMIT_STORAGE_URI', 'memory://')
    Config.SECRET_KEY = 'test-only-secret-at-least-32-characters-long'
    Config.JWT_SECRET_KEY = 'test-only-secret-at-least-32-characters-long'
    Config.RATELIMIT_STORAGE_URI = 'memory://'
    monkeypatch.setattr('services.auth_services.GetStrict', lambda key: None)

    flask_app = create_app()
    flask_app.config.update(TESTING=True)
    class FakeRedis:
        data = {}

        def ping(self):
            return True

        def get(self, key):
            return self.data.get(key)

        def set(self, key, value, ex=None, nx=False):
            if nx and key in self.data:
                return False
            self.data[key] = value
            return True

        def delete(self, key):
            return 1 if self.data.pop(key, None) is not None else 0
    monkeypatch.setattr('redis.Redis.from_url', lambda *args, **kwargs: FakeRedis())

    with flask_app.app_context():
        db.drop_all()
        db.create_all()

    yield flask_app

    with flask_app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def users(app):
    with app.app_context():
        trekker = User(
            username='trekker',
            fullname='Test Trekker',
            email='trekker@example.com',
            contact_no='1111111111',
            password=generate_password_hash('password123'),
            role='trekker',
            is_active=True,
        )
        admin = User(
            username='admin',
            fullname='Test Admin',
            email='admin@example.com',
            contact_no='2222222222',
            password=generate_password_hash('password123'),
            role='admin',
            is_active=True,
        )
        staff = User(
            username='staff',
            fullname='Test Staff',
            email='staff@example.com',
            contact_no='3333333333',
            password=generate_password_hash('password123'),
            role='staff',
            is_active=True,
        )
        db.session.add_all([trekker, admin, staff])
        db.session.commit()
        return {
            'trekker': trekker.id,
            'admin': admin.id,
            'staff': staff.id,
        }


@pytest.fixture()
def trek(app):
    with app.app_context():
        item = Trek(
            trek_name='Test Peak',
            location='Test Valley',
            difficulty='Easy',
            duration_days=2,
            available_slots=1,
            total_slots=1,
            start_date=date(2027, 1, 1),
            end_date=date(2027, 1, 3),
            description='Test trek',
            status='approved',
            activity_status='open',
        )
        db.session.add(item)
        db.session.commit()
        return item.id
