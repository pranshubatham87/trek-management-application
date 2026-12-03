import logging
import random
from datetime import datetime, timedelta

from celery_.celery_config import celery
from config.database import db
from models.models import OutboxEvent


logger = logging.getLogger(__name__)
MAX_DISPATCH_ATTEMPTS = 12


def _record_dispatch_failure(event, now, error_name):
    event.attempts += 1
    event.last_error = error_name
    if event.attempts >= MAX_DISPATCH_ATTEMPTS:
        event.status = 'dead_letter'
        logger.error(
            'Outbox event moved to dead letter after retry exhaustion',
            extra={'outbox_event_id': event.id},
        )
        return
    delay = min(300, 2 ** min(event.attempts, 8)) + random.uniform(0, 1)
    event.available_at = now + timedelta(seconds=delay)


@celery.task(name='dispatch_outbox')
def dispatch_outbox():
    now = datetime.utcnow()
    events = (
        OutboxEvent.query.filter(
            OutboxEvent.status == 'pending',
            OutboxEvent.available_at <= now,
        )
        .order_by(OutboxEvent.created_at, OutboxEvent.id)
        .with_for_update(skip_locked=True)
        .limit(100)
        .all()
    )
    dispatched = 0
    for event in events:
        task = celery.tasks.get(event.event_type)
        if task is None:
            _record_dispatch_failure(event, now, 'TaskNotRegistered')
            logger.error(
                'Outbox event task is not registered',
                extra={'outbox_event_id': event.id},
            )
            continue

        payload = event.payload
        try:
            task.apply_async(
                args=payload['args'],
                task_id=event.id,
                headers={
                    'correlation_id': payload.get('request_id', '-'),
                    'user_id': payload.get('user_id', '-'),
                },
            )
        except Exception as exc:
            _record_dispatch_failure(event, now, type(exc).__name__)
            logger.exception(
                'Failed to dispatch outbox event',
                extra={'outbox_event_id': event.id},
            )
        else:
            event.status = 'dispatched'
            event.dispatched_at = now
            event.last_error = None
            dispatched += 1

    db.session.commit()
    return {'dispatched': dispatched, 'checked': len(events)}
