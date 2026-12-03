import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {'1', 'true', 'yes', 'on'}


class Config:
    IS_PRODUCTION = os.getenv('FLASK_ENV', '').strip().lower() == 'production'
    SQL_POOL_SIZE = int(os.getenv('SQL_POOL_SIZE', '5'))
    SQL_MAX_OVERFLOW = int(os.getenv('SQL_MAX_OVERFLOW', '5'))
    SQL_POOL_RECYCLE = int(os.getenv('SQL_POOL_RECYCLE', '1800'))
    SQLALCHEMY_DATABASE_URI = os.getenv(
        'SQLALCHEMY_DATABASE_URI',
        'sqlite:///database.db',
    )
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': env_bool('SQL_POOL_PRE_PING', True),
        'hide_parameters': True,
    }
    if SQLALCHEMY_DATABASE_URI.startswith(('postgresql://', 'postgresql+')):
        SQLALCHEMY_ENGINE_OPTIONS.update({
            'pool_size': SQL_POOL_SIZE,
            'max_overflow': SQL_MAX_OVERFLOW,
            'pool_recycle': SQL_POOL_RECYCLE,
            'connect_args': {
                'options': (
                    f"-c lock_timeout={os.getenv('SQL_LOCK_TIMEOUT', '5s')} "
                    f"-c statement_timeout={os.getenv('SQL_STATEMENT_TIMEOUT', '30s')}"
                ),
            },
        })

    SECRET_KEY = os.getenv('SECRET_KEY') or os.getenv('JWT_SECRET_KEY')
    if not SECRET_KEY:
        if IS_PRODUCTION:
            raise RuntimeError('SECRET_KEY must be configured in production')
        SECRET_KEY = 'development-only-change-me'
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', SECRET_KEY)
    if IS_PRODUCTION and any(
        len(secret) < 32 or secret.startswith('replace-with-')
        for secret in (SECRET_KEY, JWT_SECRET_KEY)
    ):
        raise RuntimeError('Production signing keys must be distinct, non-placeholder secrets of at least 32 characters')
    if IS_PRODUCTION and SECRET_KEY == JWT_SECRET_KEY:
        raise RuntimeError('SECRET_KEY and JWT_SECRET_KEY must be different in production')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=int(os.getenv('JWT_ACCESS_MINUTES', '15')))
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=int(os.getenv('JWT_REFRESH_DAYS', '7')))
    JWT_TOKEN_LOCATION = ['cookies']
    JWT_ACCESS_COOKIE_NAME = 'access_token'
    JWT_REFRESH_COOKIE_NAME = 'refresh_token'
    JWT_COOKIE_SECURE = env_bool('JWT_COOKIE_SECURE', IS_PRODUCTION)
    JWT_COOKIE_SAMESITE = os.getenv('JWT_COOKIE_SAMESITE', 'Lax')
    JWT_COOKIE_CSRF_PROTECT = env_bool('JWT_COOKIE_CSRF_PROTECT', IS_PRODUCTION)
    if IS_PRODUCTION and (not JWT_COOKIE_SECURE or not JWT_COOKIE_CSRF_PROTECT):
        raise RuntimeError('Production JWT cookies require Secure and CSRF protection')
    JWT_CSRF_CHECK_FORM = False
    JWT_CSRF_IN_COOKIES = True
    JWT_ACCESS_COOKIE_PATH = '/'
    JWT_REFRESH_COOKIE_PATH = '/api/refresh'

    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            'CORS_ORIGINS',
            'http://localhost:5173,http://127.0.0.1:5173',
        ).split(',')
        if origin.strip()
    ]
    TRUSTED_PROXY_HOPS = int(os.getenv('TRUSTED_PROXY_HOPS', '0'))
    if TRUSTED_PROXY_HOPS < 0:
        raise RuntimeError('TRUSTED_PROXY_HOPS cannot be negative')
    if SQL_POOL_SIZE <= 0 or SQL_MAX_OVERFLOW < 0 or SQL_POOL_RECYCLE <= 0:
        raise RuntimeError('Database pool size and recycle settings are invalid')

    REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
    CACHE_REDIS_URL = os.getenv('CACHE_REDIS_URL', 'redis://localhost:6380/0')
    REDIS_MAX_CONNECTIONS = int(os.getenv('REDIS_MAX_CONNECTIONS', '32'))
    REDIS_SOCKET_TIMEOUT = float(os.getenv('REDIS_SOCKET_TIMEOUT', '1'))
    CACHE_REDIS_MAX_CONNECTIONS = int(os.getenv('CACHE_REDIS_MAX_CONNECTIONS', '32'))
    CACHE_REDIS_SOCKET_TIMEOUT = float(os.getenv('CACHE_REDIS_SOCKET_TIMEOUT', '1'))
    RATELIMIT_STORAGE_URI = os.getenv('RATELIMIT_STORAGE_URI', REDIS_URL)
    RATELIMIT_REDIS_MAX_CONNECTIONS = int(os.getenv('RATELIMIT_REDIS_MAX_CONNECTIONS', '64'))
    RATELIMIT_STORAGE_OPTIONS = {
        'max_connections': RATELIMIT_REDIS_MAX_CONNECTIONS,
        'socket_connect_timeout': 1,
        'socket_timeout': 1,
    }
    DEFAULT_RATE_LIMIT = os.getenv('DEFAULT_RATE_LIMIT', '300 per hour').strip()
    if not DEFAULT_RATE_LIMIT:
        raise RuntimeError('DEFAULT_RATE_LIMIT must not be empty')
    TTL = int(os.getenv('TTL', '600'))
    CACHE_TTL_JITTER = float(os.getenv('CACHE_TTL_JITTER', '0.2'))
    CACHE_LOCK_TTL = int(os.getenv('CACHE_LOCK_TTL', '30'))
    ADMIN_DASHBOARD_TTL = int(os.getenv('ADMIN_DASHBOARD_TTL', '30'))
    ALL_USER_TTL = int(os.getenv('ALL_USER_TTL', '30'))
    ALL_STAFF_TTL = int(os.getenv('ALL_STAFF_TTL', '30'))
    ALL_TREK_TTL = int(os.getenv('ALL_TREK_TTL', '30'))
    if min(
        REDIS_MAX_CONNECTIONS,
        CACHE_REDIS_MAX_CONNECTIONS,
        RATELIMIT_REDIS_MAX_CONNECTIONS,
        TTL,
        CACHE_LOCK_TTL,
        ADMIN_DASHBOARD_TTL,
        ALL_USER_TTL,
        ALL_STAFF_TTL,
        ALL_TREK_TTL,
    ) <= 0:
        raise RuntimeError('Redis pool sizes and cache TTL values must be positive')
    if REDIS_SOCKET_TIMEOUT <= 0 or CACHE_REDIS_SOCKET_TIMEOUT <= 0:
        raise RuntimeError('Redis socket timeouts must be positive')
    if not 0 <= CACHE_TTL_JITTER <= 0.9:
        raise RuntimeError('CACHE_TTL_JITTER must be between 0 and 0.9')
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
        'task_time_limit': int(os.getenv('CELERY_TASK_TIME_LIMIT', '600')),
        'task_soft_time_limit': int(os.getenv('CELERY_TASK_SOFT_TIME_LIMIT', '540')),
        'task_reject_on_worker_lost': True,
        'task_track_started': True,
        'broker_transport_options': {
            'visibility_timeout': int(os.getenv('CELERY_VISIBILITY_TIMEOUT', '3600')),
        },
        'result_expires': int(os.getenv('CELERY_RESULT_EXPIRES', '86400')),
    }
    PAYMENT_SANDBOX = env_bool('PAYMENT_SANDBOX', True)
    PAYMENT_AMOUNT_CENTS = int(os.getenv('PAYMENT_AMOUNT_CENTS', '10000'))
    if PAYMENT_AMOUNT_CENTS <= 0:
        raise RuntimeError('PAYMENT_AMOUNT_CENTS must be a positive integer')
    PAYMENT_WEBHOOK_SECRET = os.getenv('PAYMENT_WEBHOOK_SECRET', 'development-payment-secret')
    if IS_PRODUCTION and PAYMENT_SANDBOX and (
        len(PAYMENT_WEBHOOK_SECRET) < 32
        or PAYMENT_WEBHOOK_SECRET.startswith('replace-with-')
        or PAYMENT_WEBHOOK_SECRET == 'development-payment-secret'
    ):
        raise RuntimeError('A strong PAYMENT_WEBHOOK_SECRET must be configured for production sandbox payments')

    _mail_server = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    # Discard the placeholder value that ships in the example .env file.
    MAIL_SERVER = _mail_server if _mail_server != 'smtp.example.com' else 'smtp.gmail.com'
    MAIL_PORT = int(os.getenv('MAIL_PORT', '587'))
    MAIL_USE_TLS = os.getenv('MAIL_USE_TLS', 'true').lower() == 'true'
    MAIL_TIMEOUT = int(os.getenv('MAIL_TIMEOUT', '15'))
    MAIL_USERNAME = os.getenv('MAIL_USERNAME') or os.getenv('EMAIL_USERNAME')
    MAIL_PASSWORD = os.getenv('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = os.getenv('MAIL_DEFAULT_SENDER', MAIL_USERNAME)

    


