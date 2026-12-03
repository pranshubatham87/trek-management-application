from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import joinedload

from celery_.celery_config import celery
from models.models import Booking, Trek, User
from sys_cache.redis import Consume, Delete


@celery.task(
    name="daily_trek_reminders",
    autoretry_for=(RuntimeError,),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={'max_retries': 5},
)
def generate_daily_reminders():
    reminder_date = datetime.now(ZoneInfo('Asia/Kolkata')).date() + timedelta(days=1)
    bookings = (
        Booking.query.options(joinedload(Booking.user), joinedload(Booking.trek))
        .join(Booking.trek)
        .join(Booking.user)
        .filter(
            Trek.start_date == reminder_date,
            Trek.status == 'approved',
            Trek.is_deleted.is_(False),
            Booking.status == 'confirmed',
            Booking.is_deleted.is_(False),
            User.is_active.is_(True),
            User.is_deleted.is_(False),
            User.is_blacklist.is_(False),
        )
        .all()
    )
    from celery_.jobs.email_sending import send_trek_reminder

    task_ids = []
    for booking in bookings:
        delivery_key = f'daily-reminder:{reminder_date.isoformat()}:{booking.id}'
        consumed = Consume(delivery_key, 48 * 3600)
        if consumed is None:
            raise RuntimeError('Reminder deduplication store is unavailable')
        if not consumed:
            continue
        try:
            task = send_trek_reminder.delay(
                booking.user.email,
                booking.user.fullname,
                booking.trek.trek_name,
                booking.trek.location,
                booking.trek.start_date.isoformat(),
                booking.trek.description,
                delivery_key,
            )
        except Exception as exc:
            Delete(delivery_key)
            raise RuntimeError('Unable to queue trek reminder') from exc
        task_ids.append(task.id)
    return {'message': 'Daily trek reminders queued', 'reminders_queued': len(task_ids), 'task_ids': task_ids}


@celery.task(name="monthly_admin_reports")
def generate_monthly_admin_reports():
    admins = User.query.filter_by(
        role='admin',
        is_active=True,
        is_blacklist=False,
        is_deleted=False,
    ).all()
    from celery_.jobs.email_sending import send_monthly_report_email
    from celery_.jobs.monthly_report import generate_monthly_report

    reports_queued = 0
    for admin in admins:
        result = generate_monthly_report.run(admin.id, previous_month=True)
        if result.get('status_code') != 200:
            continue
        send_monthly_report_email.delay(admin.email, admin.fullname, result['file_path'])
        reports_queued += 1
    return {'message': 'Monthly admin reports queued', 'reports_queued': reports_queued}