"""Prometheus metrics, user-aware request context and OpenTelemetry tracing.

Metrics work in single-process mode (flask run / waitress) and in gunicorn
multi-worker mode. For the latter set PROMETHEUS_MULTIPROC_DIR to an empty,
writable directory *before* the workers start (docker-compose does this).

Tracing is opt-in: set OTEL_EXPORTER_OTLP_ENDPOINT (e.g. http://jaeger:4318)
or OTEL_TRACES_EXPORTER=console. Without either, no tracing code runs.
"""
import logging
import os
import time

# Create the multiprocess dir before prometheus_client imports open mmap files.
# Needed for any process that sets PROMETHEUS_MULTIPROC_DIR but doesn't run
# gunicorn (e.g. the migrate container running flask db upgrade).
_prom_dir = os.getenv('PROMETHEUS_MULTIPROC_DIR')
if _prom_dir:
    os.makedirs(_prom_dir, exist_ok=True)

from flask import Response, g, request
from flask_jwt_extended import decode_token
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    multiprocess,
)
from prometheus_client import PlatformCollector, ProcessCollector

from utils.request_context import current_user_id

logger = logging.getLogger(__name__)

# Latency buckets tuned for an API: 5 ms .. 10 s.
_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)

HTTP_REQUESTS = Counter(
    'http_requests_total', 'HTTP requests handled',
    ['method', 'endpoint', 'status'],
)
HTTP_LATENCY = Histogram(
    'http_request_duration_seconds', 'HTTP request latency in seconds',
    ['method', 'endpoint'], buckets=_BUCKETS,
)
HTTP_IN_FLIGHT = Gauge(
    'http_requests_in_flight', 'HTTP requests currently being processed',
    multiprocess_mode='livesum',
)
BOOKING_ATTEMPTS = Counter(
    'trek_booking_attempts_total', 'Booking attempts by outcome', ['outcome'],
)
LOGIN_ATTEMPTS = Counter(
    'auth_login_attempts_total', 'Login attempts by outcome', ['outcome'],
)
CACHE_LOOKUPS = Counter(
    'cache_lookups_total', 'Cache-aside lookups', ['result'],  # hit|miss|error|wait_fallback
)
REDIS_ERRORS = Counter(
    'redis_errors_total', 'Redis operations that failed', ['component'],
)

_SKIP_PATHS = {'/metrics', '/health/live'}


def _endpoint_label():
    rule = request.url_rule
    return rule.rule if rule is not None else 'unmatched'


def _identify_user_from_cookie(app):
    """Best-effort user id for log correlation (signature+expiry checked).

    Used only for logging/tracing, never for authorization.
    """
    token = request.cookies.get(app.config.get('JWT_ACCESS_COOKIE_NAME', 'access_token'))
    if not token:
        return None
    try:
        return str(decode_token(token, allow_expired=False).get('sub'))
    except Exception:
        return None


def init_metrics(app):
    @app.before_request
    def _telemetry_before():
        g._metrics_start = time.perf_counter()
        g._metrics_counted = request.path not in _SKIP_PATHS
        if g._metrics_counted:
            HTTP_IN_FLIGHT.inc()
        user_id = _identify_user_from_cookie(app)
        if user_id:
            g.user_id = user_id
            current_user_id.set(user_id)
            _tag_span(user_id)

    @app.after_request
    def _telemetry_after(response):
        if g.get('_metrics_counted'):
            endpoint = _endpoint_label()
            elapsed = time.perf_counter() - g.get('_metrics_start', time.perf_counter())
            HTTP_REQUESTS.labels(request.method, endpoint, str(response.status_code)).inc()
            HTTP_LATENCY.labels(request.method, endpoint).observe(elapsed)
            HTTP_IN_FLIGHT.dec()
            g._metrics_counted = False
        return response

    @app.teardown_request
    def _telemetry_teardown(exc):
        # Unhandled exception paths skip after_request on some servers.
        if g.get('_metrics_counted'):
            HTTP_IN_FLIGHT.dec()
            g._metrics_counted = False

    @app.get('/metrics')
    def metrics():
        if os.getenv('PROMETHEUS_MULTIPROC_DIR'):
            registry = CollectorRegistry()
            multiprocess.MultiProcessCollector(registry)
            # Expose per-process resource metrics (CPU, RSS, FDs, GC) for
            # the worker serving this request. Without these two collectors
            # the custom registry omits all process-level metrics.
            ProcessCollector(registry=registry)
            PlatformCollector(registry=registry)
            payload = generate_latest(registry)
        else:
            payload = generate_latest()
        return Response(payload, mimetype=CONTENT_TYPE_LATEST)


def _tag_span(user_id):
    try:
        from opentelemetry import trace
        span = trace.get_current_span()
        if span.is_recording():
            span.set_attribute('enduser.id', user_id)
    except Exception:  # tracing must never break a request
        pass


class TraceContextFilter(logging.Filter):
    """Adds trace_id / span_id to every log record when a span is active."""

    def filter(self, record):
        record.trace_id = '-'
        record.span_id = '-'
        try:
            from opentelemetry import trace
            ctx = trace.get_current_span().get_span_context()
            if ctx and ctx.is_valid:
                record.trace_id = format(ctx.trace_id, '032x')
                record.span_id = format(ctx.span_id, '016x')
        except Exception:
            pass
        return True


def init_tracing(app):
    """Enable OpenTelemetry when configured. Returns True if enabled."""
    endpoint = os.getenv('OTEL_EXPORTER_OTLP_ENDPOINT', '').strip()
    exporter_kind = os.getenv('OTEL_TRACES_EXPORTER', '').strip().lower()
    if not endpoint and exporter_kind != 'console':
        return False
    try:
        from opentelemetry import trace
        from opentelemetry.instrumentation.flask import FlaskInstrumentor
        from opentelemetry.instrumentation.redis import RedisInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

        resource = Resource.create({
            'service.name': os.getenv('OTEL_SERVICE_NAME', 'trek-backend'),
            'service.instance.id': os.getenv('HOSTNAME', str(os.getpid())),
            'deployment.environment': os.getenv('FLASK_ENV', 'development'),
        })
        provider = TracerProvider(resource=resource)
        if exporter_kind == 'console':
            exporter = ConsoleSpanExporter()
        else:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            exporter = OTLPSpanExporter(endpoint=endpoint.rstrip('/') + '/v1/traces', timeout=3)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)

        FlaskInstrumentor().instrument_app(
            app, excluded_urls='metrics,health/live',
        )
        RedisInstrumentor().instrument()
        with app.app_context():
            from config.database import db
            from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
            SQLAlchemyInstrumentor().instrument(engine=db.engine)
        logger.info('OpenTelemetry tracing enabled', extra={'otel_endpoint': endpoint or 'console'})
        return True
    except Exception:
        logger.exception('OpenTelemetry setup failed; continuing without tracing')
        return False
