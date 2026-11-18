import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

class Config:
    SQLALCHEMY_DATABASE_URI = os.getenv('SQLALCHEMY_DATABASE_URI')

    SECRET_KEY = os.getenv('SECRET_KEY')
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', SECRET_KEY)
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=int(os.getenv('JWT_ACCESS_MINUTES', '15')))
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=int(os.getenv('JWT_REFRESH_DAYS', '7')))
    JWT_TOKEN_LOCATION = ['cookies']
    JWT_ACCESS_COOKIE_NAME = 'access_token'
    JWT_REFRESH_COOKIE_NAME = 'refresh_token'
    JWT_COOKIE_SECURE = False
    JWT_COOKIE_SAMESITE = 'Lax'
    JWT_COOKIE_CSRF_PROTECT = False

    REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
    TTL = int(os.getenv('TTL', '600'))
    ADMIN_DASHBOARD_TTL = int(os.getenv('ADMIN_DASHBOARD_TTL', '30'))
    ALL_USER_TTL = int(os.getenv('ALL_USER_TTL', '30'))
    ALL_STAFF_TTL = int(os.getenv('ALL_STAFF_TTL', '30'))
    ALL_TREK_TTL = int(os.getenv('ALL_TREK_TTL', '30'))
    DASHBOARD_CACHE_KEY = 'admin:dashboard:data'
    GET_ALL_USERS = 'all_user:data'
    GET_ALL_STAFF = 'all_staff:data'
    GET_ALL_TREK = "all_trek:data"


    CELERY_BROKER_URL = os.getenv('CELERY_BROKER_URL', REDIS_URL)
    CELERY_RESULT_BACKEND = os.getenv('CELERY_RESULT_BACKEND', REDIS_URL)
    CELERY = {
        'broker_url': CELERY_BROKER_URL,
        'result_backend': CELERY_RESULT_BACKEND,
        'task_serializer': 'json',
        'result_serializer': 'json',
        'accept_content': ['json'],
        'timezone': 'Asia/Kolkata',
        'enable_utc': True,
        'task_track_started': True,
        'task_acks_late': True,
        'worker_prefetch_multiplier': 1,
        'task_default_queue': 'default',
    }

    MAIL_SERVER = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    MAIL_PORT = int(os.getenv('MAIL_PORT', '587'))
    MAIL_USE_TLS = os.getenv('MAIL_USE_TLS', 'true').lower() == 'true'
    MAIL_TIMEOUT = int(os.getenv('MAIL_TIMEOUT', '15'))
    MAIL_USERNAME = os.getenv('MAIL_USERNAME') or os.getenv('EMAIL_USERNAME')
    MAIL_PASSWORD = os.getenv('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = os.getenv('MAIL_DEFAULT_SENDER', MAIL_USERNAME)

    


