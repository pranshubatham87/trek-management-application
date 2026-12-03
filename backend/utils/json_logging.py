import json
import logging
import os
import socket
import sys
from datetime import datetime, timezone

from utils.request_context import RequestContextFilter

SERVICE = os.getenv('OTEL_SERVICE_NAME', 'trek-backend')
INSTANCE = os.getenv('HOSTNAME') or socket.gethostname()


class JsonLogFormatter(logging.Formatter):
    def format(self, record):
        data = {
            'timestamp': datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'request_id': getattr(record, 'request_id', '-'),
            'user_id': getattr(record, 'user_id', '-'),
            'trace_id': getattr(record, 'trace_id', '-'),
            'span_id': getattr(record, 'span_id', '-'),
            'service': SERVICE,
            'instance': INSTANCE,
        }
        for field in ('method', 'path', 'status_code', 'duration_ms', 'outbox_event_id', 'trek_id', 'otel_endpoint'):
            value = getattr(record, field, None)
            if value is not None:
                data[field] = value
        if record.exc_info:
            data['exception'] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=True)


def configure_json_logging(level='INFO'):
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())
    handler.addFilter(RequestContextFilter())
    from utils.telemetry import TraceContextFilter
    handler.addFilter(TraceContextFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
