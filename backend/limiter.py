from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from config.config import Config


limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[Config.DEFAULT_RATE_LIMIT],
    storage_options=Config.RATELIMIT_STORAGE_OPTIONS,
    swallow_errors=False,
    in_memory_fallback_enabled=False,
)
