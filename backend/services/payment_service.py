import hashlib
import hmac
import secrets

from flask import current_app
from sqlalchemy.exc import IntegrityError

from config.database import db
from models.models import Booking, Payment, ProcessedWebhook
from sqlalchemy.orm.exc import StaleDataError
import logging


logger = logging.getLogger(__name__)


def create_sandbox_payment(user_id, booking_id, idempotency_key):
    if not isinstance(idempotency_key, str) or not idempotency_key.strip():
        return {'message': 'A valid idempotency key is required', 'status_code': 400}
    idempotency_key = idempotency_key.strip()
    if len(idempotency_key) > 255:
        return {'message': 'Idempotency key is too long', 'status_code': 400}

    booking = Booking.query.with_for_update().filter_by(
        id=booking_id,
        user_id=user_id,
        is_deleted=False,
    ).first()
    if not booking:
        return {'message': 'Booking not found', 'status_code': 404}
    if booking.status.lower() not in ('confirmed', 'completed'):
        return {'message': 'Payment is only available for confirmed bookings', 'status_code': 409}
    existing = Payment.query.filter_by(idempotency_key=idempotency_key).first()
    if existing:
        if existing.booking_id != booking.id:
            return {'message': 'Idempotency key is already used for another operation', 'status_code': 409}
        return serialize_payment(existing, 200)

    existing_for_booking = Payment.query.filter_by(booking_id=booking.id).first()
    if existing_for_booking:
        return serialize_payment(existing_for_booking, 200)
    if booking.payment_status.lower() == 'paid':
        return {'message': 'This booking is already paid', 'status_code': 409}

    payment = Payment(
        booking_id=booking.id,
        idempotency_key=idempotency_key,
        amount=int(current_app.config.get('PAYMENT_AMOUNT_CENTS', '10000')),
        currency='INR',
        status='pending',
        provider_payment_id=f'pay_sandbox_{secrets.token_hex(12)}',
    )
    db.session.add(payment)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        payment = Payment.query.filter_by(idempotency_key=idempotency_key).first()
        if payment and payment.booking_id == booking.id:
            return serialize_payment(payment, 200)
        return {'message': 'Payment idempotency conflict', 'status_code': 409}
    except Exception:
        db.session.rollback()
        logger.exception('Sandbox payment persistence failed for booking %s', booking_id)
        return {'message': 'Unable to start payment right now', 'status_code': 503}
    return serialize_payment(payment, 201)


def serialize_payment(payment, status_code):
    return {
        'message': 'Sandbox payment created',
        'status_code': status_code,
        'payment_id': payment.provider_payment_id,
        'booking_id': payment.booking_id,
        'amount': payment.amount,
        'currency': payment.currency,
        'status': payment.status,
    }


def verify_webhook_signature(raw_body, signature):
    secret = current_app.config['PAYMENT_WEBHOOK_SECRET'].encode()
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    supplied = (signature or '').strip().lower()
    if supplied.startswith('sha256='):
        supplied = supplied.split('=', 1)[1]
    return hmac.compare_digest(expected, supplied)


def process_sandbox_webhook(event_id, event_type, payment_id):
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 255:
        return {'message': 'A valid event_id is required', 'status_code': 400}
    if not isinstance(payment_id, str) or not payment_id.strip() or len(payment_id) > 255:
        return {'message': 'A valid payment_id is required', 'status_code': 400}
    if not isinstance(event_type, str) or not event_type.strip():
        return {'message': 'A valid event_type is required', 'status_code': 400}
    event_id = event_id.strip()
    payment_id = payment_id.strip()
    event_type = event_type.strip()

    existing = ProcessedWebhook.query.filter_by(event_id=event_id).first()
    if existing:
        if existing.payment_id != payment_id:
            return {'message': 'Webhook event ID is already used for another payment', 'status_code': 409}
        return {'message': 'Webhook already processed', 'status_code': 200, 'event_id': event_id}

    payment = Payment.query.with_for_update().filter_by(
        provider_payment_id=payment_id,
    ).first()
    if not payment:
        return {'message': 'Payment not found', 'status_code': 404}

    next_status_by_event = {
        'payment.succeeded': 'paid',
        'payment.failed': 'failed',
        'payment.ambiguous': 'ambiguous',
    }
    next_status = next_status_by_event.get(event_type)
    if next_status is None:
        return {'message': 'Unsupported webhook event', 'status_code': 400}

    allowed_transitions = {
        'created': {'paid', 'failed', 'ambiguous'},
        'pending': {'paid', 'failed', 'ambiguous'},
        'ambiguous': {'paid', 'failed'},
        'failed': set(),
        'paid': set(),
    }
    if next_status not in allowed_transitions.get(payment.status, set()):
        return {'message': 'Payment is already in a terminal state', 'status_code': 409}

    if next_status == 'paid':
        payment.status = next_status
        booking = db.session.get(Booking, payment.booking_id)
        if booking:
            booking.payment_status = 'paid'
    else:
        payment.status = next_status

    db.session.add(ProcessedWebhook(event_id=event_id, payment_id=payment_id))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        duplicate = ProcessedWebhook.query.filter_by(event_id=event_id).first()
        if duplicate and duplicate.payment_id == payment_id:
            return {'message': 'Webhook already processed', 'status_code': 200, 'event_id': event_id}
        return {'message': 'Webhook event ID is already used for another payment', 'status_code': 409}
    except StaleDataError:
        db.session.rollback()
        return {'message': 'Payment changed concurrently; retry webhook delivery', 'status_code': 503}
    except Exception:
        db.session.rollback()
        logger.exception('Payment webhook processing failed for event %s', event_id)
        return {'message': 'Unable to process payment webhook right now', 'status_code': 503}
    return {
        'message': 'Webhook processed',
        'status_code': 200,
        'event_id': event_id,
        'payment_status': payment.status,
    }
