import uuid
import os
import re
import time
from flask import Flask, g, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_migrate import Migrate
from redis.exceptions import RedisError
from werkzeug.middleware.proxy_fix import ProxyFix
from config.database import db, init_db
from config.config import Config
from routes.auth_routes import auth_bp
from routes.admin_routes import admin_bp
from routes.staff_routes import staff_bp
from routes.user_routes import user_bp
from routes.payment_routes import payment_bp
from services.auth_services import configure_jwt
from limiter import limiter
from utils.json_logging import configure_json_logging
from utils.telemetry import REDIS_ERRORS, init_metrics, init_tracing
from utils.request_context import current_request_id, current_user_id
from werkzeug.exceptions import HTTPException

def create_app():
    flask_app = Flask(__name__)
    flask_app.config.from_object(Config)
    trusted_proxy_hops = flask_app.config['TRUSTED_PROXY_HOPS']
    if trusted_proxy_hops:
        flask_app.wsgi_app = ProxyFix(
            flask_app.wsgi_app,
            x_for=trusted_proxy_hops,
            x_proto=trusted_proxy_hops,
            x_host=trusted_proxy_hops,
        )

    configure_json_logging(os.getenv('LOG_LEVEL', 'INFO').upper())

    CORS(
        flask_app,
        origins=flask_app.config['CORS_ORIGINS'],
        supports_credentials=True,
    )
    limiter.init_app(flask_app)
    jwt = JWTManager(flask_app)
    configure_jwt(jwt)
    init_db(flask_app)
    Migrate(flask_app, db)
    init_tracing(flask_app)
    flask_app.register_blueprint(auth_bp, url_prefix='/api')
    flask_app.register_blueprint(admin_bp, url_prefix='/admin')
    flask_app.register_blueprint(staff_bp, url_prefix='/staff')
    flask_app.register_blueprint(user_bp, url_prefix='/user')
    flask_app.register_blueprint(payment_bp, url_prefix='/api/payments')

    @flask_app.before_request
    def add_correlation_id():
        supplied = request.headers.get('X-Correlation-ID', '')
        g.correlation_id = supplied if re.fullmatch(r'[A-Za-z0-9._-]{1,128}', supplied) else uuid.uuid4().hex
        g.request_started_at = time.perf_counter()
        g.request_context_tokens = (
            current_request_id.set(g.correlation_id),
            current_user_id.set('-'),
        )

    @flask_app.after_request
    def add_correlation_header(response):
        response.headers['X-Correlation-ID'] = g.get('correlation_id', '')
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        flask_app.logger.info(
            'request completed',
            extra={
                'request_id': g.get('correlation_id', '-'),
                'user_id': g.get('user_id', '-'),
                'method': request.method,
                'path': request.path,
                'status_code': response.status_code,
                'duration_ms': round((time.perf_counter() - g.get('request_started_at', time.perf_counter())) * 1000, 2),
            },
        )
        tokens = g.get('request_context_tokens')
        if tokens:
            current_request_id.reset(tokens[0])
            current_user_id.reset(tokens[1])
        return response

    # Registered after add_correlation_id so its user-id tagging is not reset.
    init_metrics(flask_app)

    @flask_app.errorhandler(HTTPException)
    def handle_http_error(error):
        return jsonify(error=error.name, message=error.description), error.code

    @flask_app.errorhandler(RedisError)
    def handle_redis_unavailable(error):
        REDIS_ERRORS.labels('required').inc()
        flask_app.logger.exception('Required Redis operation failed')
        return jsonify(
            error='dependency_unavailable',
            message='A required service is temporarily unavailable.',
            request_id=g.get('correlation_id'),
        ), 503

    @flask_app.errorhandler(Exception)
    def handle_unexpected_error(error):
        flask_app.logger.exception('Unhandled request exception')
        return jsonify(
            error='internal_server_error',
            message='An unexpected error occurred. Please retry later.',
            request_id=g.get('correlation_id'),
        ), 500

    @flask_app.get('/health/live')
    @limiter.exempt
    def liveness():
        return jsonify(status='alive'), 200

    @flask_app.get('/health/ready')
    @limiter.exempt
    def readiness():
        from sqlalchemy import text
        from config.database import db
        try:
            db.session.execute(text('SELECT 1'))
            db.session.commit()
        except Exception:
            flask_app.logger.exception('Database readiness check failed')
            return jsonify(status='not_ready', dependency='database'), 503
        try:
            import redis
            redis.Redis.from_url(
                flask_app.config['REDIS_URL'],
                socket_connect_timeout=1,
                socket_timeout=1,
            ).ping()
        except Exception:
            flask_app.logger.exception('Redis readiness check failed')
            return jsonify(status='not_ready', dependency='redis'), 503
        return jsonify(status='ready'), 200

    return flask_app


app = create_app()

if __name__ == '__main__':
    app.run(
        host=os.getenv('HOST', '127.0.0.1'),
        port=int(os.getenv('PORT', '8000')),
        debug=os.getenv('FLASK_DEBUG', 'false').lower() == 'true',
    )