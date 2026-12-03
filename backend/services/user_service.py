import logging
import re
import hashlib
import uuid
import random
import time

from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.orm import joinedload
from werkzeug.security import generate_password_hash

from config.database import db
from models.models import Booking, IdempotencyRecord, OutboxEvent, Payment, Trek, User
from config.config import Config
from sys_cache.redis import DeleteCache, GetOrSetJSON
from utils.request_context import current_request_id


logger = logging.getLogger(__name__)


def _is_retryable_database_error(error):
    original = error.orig
    sqlstate = getattr(original, 'sqlstate', None) or getattr(original, 'pgcode', None)
    if sqlstate in {'40P01', '40001', '55P03'}:
        return True
    return 'database is locked' in str(original).lower()


def _retry_database_operation(operation, function, *args):
    for attempt in range(3):
        try:
            return function(*args)
        except OperationalError as error:
            db.session.rollback()
            if not _is_retryable_database_error(error):
                logger.exception('Database operation failed: %s', operation)
                return {"message": "Unable to complete the request right now", "status_code": 503}
            if attempt == 2:
                logger.exception('Database contention retry budget exhausted: %s', operation)
                return {"message": "The service is busy; please retry shortly", "status_code": 503}
            time.sleep((0.025 * (2 ** attempt)) + random.uniform(0, 0.025))
    return {"message": "The service is busy; please retry shortly", "status_code": 503}


def _get_active_user(user_id):
    return User.query.filter_by(
        id=user_id,
        role='trekker',
        is_active=True,
        is_blacklist=False,
        is_deleted=False,
    ).first()


def _serialize_trek(trek):
    return {
        'id': trek.id,
        'name': trek.trek_name,
        'location': trek.location,
        'difficulty': trek.difficulty,
        'duration_days': trek.duration_days,
        'status': trek.status,
        'activity_status': trek.activity_status,
        'available_slots': trek.available_slots,
        'total_slots': trek.total_slots,
        'start_date': trek.start_date.isoformat(),
        'end_date': trek.end_date.isoformat(),
        'description': trek.description,
    }


def _serialize_booking(booking):
    trek = booking.trek
    return {
        'id': booking.id,
        'trek_id': trek.id,
        'trek_name': trek.trek_name,
        'location': trek.location,
        'status': booking.status.lower(),
        'payment_status': booking.payment_status.lower(),
        'trek_activity_status': booking.trek.activity_status.lower(),
        'booking_date': booking.booking_date.isoformat(),
        'start_date': trek.start_date.isoformat(),
        'end_date': trek.end_date.isoformat(),
    }


def _user_bookings(user_id):
    return Booking.query.options(
        joinedload(Booking.trek),
    ).filter_by(
        user_id=user_id,
        is_deleted=False,
    ).order_by(Booking.booking_date.desc(), Booking.id.desc()).all()


def user_dashboard(user_id):
    user = _get_active_user(user_id)
    if not user:
        return {"message": "Active user not found", "status_code": 404}

    available_treks = Trek.query.filter_by(
        status='approved',
        activity_status='open',
        is_deleted=False,
    ).filter(Trek.available_slots > 0).order_by(Trek.start_date, Trek.id).all()
    bookings = _user_bookings(user_id)
    return {
        "message": "User dashboard fetched successfully",
        "status_code": 200,
        "available_treks": [_serialize_trek(trek) for trek in available_treks],
        "booked_treks": [_serialize_booking(booking) for booking in bookings],
        "total_bookings": len(bookings),
    }


def book_trek(user_id, trek_id, idempotency_key=None):
    if idempotency_key is not None:
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            return {"message": "A valid idempotency key is required", "status_code": 400}
        idempotency_key = idempotency_key.strip()
        if len(idempotency_key) > 255:
            return {"message": "Idempotency key is too long", "status_code": 400}
    return _retry_database_operation(
        'booking',
        _book_trek_once,
        user_id,
        trek_id,
        idempotency_key,
    )


def _book_trek_once(user_id, trek_id, idempotency_key=None):
    try:
        user = User.query.with_for_update().filter_by(
            id=user_id,
            role='trekker',
            is_active=True,
            is_blacklist=False,
            is_deleted=False,
        ).first()
        if not user:
            return {"message": "Active user not found", "status_code": 404}

        record_key = None
        scope = f'booking:{trek_id}'
        if idempotency_key:
            record_key = hashlib.sha256(
                f'{user_id}:booking:{idempotency_key}'.encode(),
            ).hexdigest()
            existing_record = db.session.get(IdempotencyRecord, record_key)
            if existing_record:
                if existing_record.scope != scope:
                    return {
                        "message": "Idempotency-Key was already used for a different booking",
                        "status_code": 409,
                    }
                return existing_record.result_body

        trek = Trek.query.with_for_update().filter_by(
            id=trek_id,
            status='approved',
            activity_status='open',
            is_deleted=False,
        ).first()
        if not trek:
            return {"message": "Approved open trek not found", "status_code": 404}

        existing_booking = Booking.query.filter(
            Booking.user_id == user_id,
            Booking.trek_id == trek_id,
            Booking.is_deleted.is_(False),
            func.lower(Booking.status) != 'cancelled',
        ).first()
        if existing_booking:
            return {"message": "You already have an active booking for this trek", "status_code": 409}

        reserved = db.session.execute(
            update(Trek)
            .where(
                Trek.id == trek.id,
                Trek.status == 'approved',
                Trek.activity_status == 'open',
                Trek.is_deleted.is_(False),
                Trek.available_slots > 0,
                Trek.version_id == trek.version_id,
            )
            .values(
                available_slots=Trek.available_slots - 1,
                version_id=Trek.version_id + 1,
            )
            .execution_options(synchronize_session=False)
        )
        if reserved.rowcount != 1:
            db.session.rollback()
            return {"message": "No slots are currently available", "status_code": 409}

        booking = Booking(
            slot_number=0,
            user_id=user_id,
            trek_id=trek_id,
            status='confirmed',
        )
        db.session.add(booking)
        db.session.flush()
        booking.slot_number = booking.id
        db.session.flush()
        booking_id = booking.id
        slot_number = booking.slot_number
        result = {
            "message": "Trek booked successfully",
            "status_code": 201,
            "booking_id": booking_id,
            "slot_number": slot_number,
            "email_notification": {"status": "queued"},
        }
        db.session.add(OutboxEvent(
            id=uuid.uuid4().hex,
            event_type='send_booking_confirmation_email',
            payload={
                'args': [
                    user.email,
                    user.fullname,
                    booking_id,
                    trek.trek_name,
                    trek.location,
                    trek.start_date.isoformat(),
                    slot_number,
                ],
                'request_id': current_request_id.get(),
                'user_id': str(user_id),
            },
        ))
        if record_key:
            db.session.add(IdempotencyRecord(
                key=record_key,
                scope=scope,
                result_status=201,
                result_body=result,
            ))
        db.session.commit()
        DeleteCache('user:available_treks')
        return result
    except IntegrityError:
        db.session.rollback()
        return {"message": "Booking conflicts with an existing booking", "status_code": 409}
    except StaleDataError:
        db.session.rollback()
        return {"message": "Booking conflicted with another update; please retry", "status_code": 409}
    except OperationalError as error:
        db.session.rollback()
        raise error
    except Exception:
        db.session.rollback()
        logger.exception('Booking failed for trek %s', trek_id)
        return {"message": "Unable to complete booking right now", "status_code": 500}


def cancel_booking(booking_id, user_id):
    return _retry_database_operation(
        'booking cancellation',
        _cancel_booking_once,
        booking_id,
        user_id,
    )


def _cancel_booking_once(booking_id, user_id):
    try:
        user = User.query.with_for_update().filter_by(
            id=user_id,
            role='trekker',
            is_active=True,
            is_blacklist=False,
            is_deleted=False,
        ).first()
        if not user:
            return {"message": "Active user not found", "status_code": 404}

        booking_ref = Booking.query.filter_by(
            id=booking_id,
            user_id=user_id,
            is_deleted=False,
        ).first()
        if not booking_ref:
            return {"message": "Booking not found", "status_code": 404}

        trek = Trek.query.with_for_update().filter_by(
            id=booking_ref.trek_id,
            is_deleted=False,
        ).first()
        booking = Booking.query.with_for_update().filter_by(
            id=booking_id,
            user_id=user_id,
            is_deleted=False,
        ).first()
        if not booking or not trek:
            return {"message": "Booking not found", "status_code": 404}
        current_status = booking.status.lower()
        if current_status == 'cancelled':
            return {"message": "Booking is already cancelled", "status_code": 200}
        if current_status not in ('pending', 'confirmed'):
            return {"message": "Booking cannot be cancelled", "status_code": 400}

        if trek.activity_status in ('started', 'completed'):
            return {"message": "Booking cannot be cancelled after the trek has started", "status_code": 400}

        released = db.session.execute(
            update(Trek)
            .where(
                Trek.id == trek.id,
                Trek.version_id == trek.version_id,
                Trek.available_slots < Trek.total_slots,
            )
            .values(
                available_slots=Trek.available_slots + 1,
                version_id=Trek.version_id + 1,
            )
            .execution_options(synchronize_session=False)
        )
        if released.rowcount != 1:
            db.session.rollback()
            return {"message": "Trek inventory changed; refresh and retry", "status_code": 409}
        booking.status = 'cancelled'
        db.session.add(OutboxEvent(
            id=uuid.uuid4().hex,
            event_type='send_booking_cancellation_email',
            payload={
                'args': [
                    user.email,
                    user.fullname,
                    booking.id,
                    trek.trek_name,
                    trek.location,
                    trek.start_date.isoformat(),
                ],
                'request_id': current_request_id.get(),
                'user_id': str(user_id),
            },
        ))
        db.session.commit()
        DeleteCache('user:available_treks')

        return {
            "message": "Booking cancelled successfully",
            "status_code": 200,
            "email_notification": {"status": "queued"},
        }
    except StaleDataError:
        db.session.rollback()
        return {"message": "Booking changed concurrently; please refresh and retry", "status_code": 409}
    except OperationalError as error:
        db.session.rollback()
        raise error
    except Exception:
        db.session.rollback()
        logger.exception('Cancellation failed for booking %s', booking_id)
        return {"message": "Unable to cancel booking right now", "status_code": 500}


def get_user_bookings(user_id):
    if not _get_active_user(user_id):
        return {"message": "Active user not found", "status_code": 404}
    try:
        bookings = _user_bookings(user_id)
        return {
            "message": "Booking history fetched successfully",
            "status_code": 200,
            "total": len(bookings),
            "bookings": [_serialize_booking(booking) for booking in bookings],
        }
    except Exception:
        logger.exception('Booking history query failed for user %s', user_id)
        return {"message": "Unable to fetch bookings right now", "status_code": 503}


def get_available_treks(location=None, difficulty=None, search=None, min_duration=None, max_duration=None):
    try:
        try:
            min_days = int(min_duration) if min_duration not in (None, '') else None
            max_days = int(max_duration) if max_duration not in (None, '') else None
        except (TypeError, ValueError):
            return {"message": "Duration filters must be positive integers", "status_code": 400}
        if (min_days is not None and min_days < 1) or (max_days is not None and max_days < 1):
            return {"message": "Duration filters must be positive integers", "status_code": 400}
        if min_days is not None and max_days is not None and min_days > max_days:
            return {"message": "Minimum duration cannot exceed maximum duration", "status_code": 400}

        treks = GetOrSetJSON(
            'user:available_treks',
            lambda: [
                _serialize_trek(trek)
                for trek in Trek.query.filter_by(
                    status='approved',
                    activity_status='open',
                    is_deleted=False,
                ).filter(Trek.available_slots > 0).order_by(Trek.start_date, Trek.id).all()
            ],
            min(Config.TTL, 30),
            Config.CACHE_TTL_JITTER,
        )

        if location:
            location_query = location.strip().casefold()
            treks = [trek for trek in treks if location_query in trek['location'].casefold()]
        if difficulty:
            difficulty_query = difficulty.strip().casefold()
            treks = [trek for trek in treks if difficulty_query in trek['difficulty'].casefold()]
        if search:
            search_query = search.strip().casefold()
            treks = [
                trek for trek in treks
                if search_query in trek['name'].casefold() or search_query in trek['location'].casefold()
            ]
        if min_days is not None:
            treks = [trek for trek in treks if trek['duration_days'] >= min_days]
        if max_days is not None:
            treks = [trek for trek in treks if trek['duration_days'] <= max_days]

        return {
            "message": "Available treks fetched successfully",
            "status_code": 200,
            "total": len(treks),
            "treks": treks,
        }
    except Exception:
        logger.exception('Trek search failed')
        return {"message": "Unable to fetch treks right now", "status_code": 503}


def get_user_profile(user_id):
    user = _get_active_user(user_id)
    if not user:
        return {"message": "Active user not found", "status_code": 404}
    return {
        "message": "Profile fetched successfully",
        "status_code": 200,
        "user": {
            'id': user.id,
            'username': user.username,
            'fullname': user.fullname,
            'email': user.email,
            'contact_no': user.contact_no,
            'role': user.role,
        },
    }


def update_profile(user_id, body):
    user = User.query.with_for_update().filter_by(
        id=user_id,
        role='trekker',
        is_active=True,
        is_blacklist=False,
        is_deleted=False,
    ).first()
    if not user:
        return {"message": "Active user not found", "status_code": 404}
    if not isinstance(body, dict) or not body:
        return {"message": "Provide at least one profile field to update", "status_code": 400}

    allowed_fields = ('username', 'fullname', 'email', 'contact_no', 'password')
    unknown_fields = set(body) - set(allowed_fields)
    if unknown_fields:
        return {"message": f"Unsupported profile fields: {', '.join(sorted(unknown_fields))}", "status_code": 400}

    for field in ('username', 'fullname', 'email', 'contact_no'):
        if field not in body:
            continue
        value = str(body[field]).strip()
        if not value:
            return {"message": f"{field} cannot be empty", "status_code": 400}
        if field == 'email':
            value = value.lower()
            if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', value):
                return {"message": "Invalid email format", "status_code": 400}
        if field == 'contact_no' and not re.fullmatch(r'\+?[0-9]{7,15}', value):
            return {"message": "Invalid contact number", "status_code": 400}
        setattr(user, field, value)

    if 'password' in body:
        password = str(body['password'])
        if len(password) < 8:
            return {"message": "Password must contain at least 8 characters", "status_code": 400}
        user.password = generate_password_hash(password)

    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Profile changed in another request; reload and retry", "status_code": 409}
    except IntegrityError:
        db.session.rollback()
        return {"message": "Username, email, or contact number already exists", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Profile update failed for user %s', user_id)
        return {"message": "Unable to update profile right now", "status_code": 503}
    return {"message": "Profile updated successfully", "status_code": 200}


def simulate_booking_payment(user_id, booking_id):
    booking = Booking.query.with_for_update().filter_by(
        id=booking_id,
        user_id=user_id,
        is_deleted=False,
    ).first()
    if not booking:
        return {"message": "Booking not found", "status_code": 404}
    if booking.status.lower() not in ('confirmed', 'completed'):
        return {"message": "Payment is only available for confirmed bookings", "status_code": 400}
    if booking.payment_status.lower() == 'paid':
        return {"message": "This booking is already marked as paid", "status_code": 200}
    if Payment.query.filter_by(booking_id=booking.id).first():
        return {
            "message": "A sandbox payment attempt already exists for this booking",
            "status_code": 409,
        }

    booking.payment_status = 'paid'
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Booking changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Payment simulation failed for booking %s', booking_id)
        return {"message": "Unable to update payment status right now", "status_code": 503}
    return {
        "message": "Demo payment completed successfully",
        "status_code": 200,
        "booking_id": booking.id,
        "payment_status": booking.payment_status,
    }
