from contextvars import ContextVar


current_request_id = ContextVar('request_id', default='-')
current_user_id = ContextVar('user_id', default='-')


class RequestContextFilter:
    def filter(self, record):
        if not hasattr(record, 'request_id'):
            record.request_id = current_request_id.get()
        if not hasattr(record, 'user_id'):
            record.user_id = current_user_id.get()
        return True
