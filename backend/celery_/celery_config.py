from celery import Celery, Task
from celery.schedules import crontab, schedule
from flask_mail import Mail
from utils.request_context import current_request_id, current_user_id

mail = Mail()


def create_celery_app():
        from app import create_app

        flask_app = create_app()

        class FlaskTask(Task):
                abstract = True

                def __call__(self, *args, **kwargs):
                        headers = getattr(self.request, 'headers', {}) or {}
                        request_token = current_request_id.set(headers.get('correlation_id', '-'))
                        user_token = current_user_id.set(headers.get('user_id', '-'))
                        try:
                                with flask_app.app_context():
                                        return self.run(*args, **kwargs)
                        finally:
                                current_request_id.reset(request_token)
                                current_user_id.reset(user_token)

        celery_app = Celery(flask_app.import_name, task_cls=FlaskTask)
        celery_app.config_from_object(flask_app.config['CELERY'])
        celery_app.conf.beat_schedule = {
                'daily-upcoming-trek-reminders': {
                        'task': 'daily_trek_reminders',
                        'schedule': crontab(hour=8, minute=0),
                },
                'monthly-admin-reports': {
                        'task': 'monthly_admin_reports',
                        'schedule': crontab(day_of_month=1, hour=9, minute=0),
                },
                'dispatch-transactional-outbox': {
                        'task': 'dispatch_outbox',
                        'schedule': schedule(run_every=15.0),
                },
        }
        celery_app.flask_app = flask_app
        mail.init_app(flask_app)
        return celery_app


celery = create_celery_app()

from .jobs import booking_history, daily_reminders, email_sending, monthly_report, outbox  # noqa: F401, E402

