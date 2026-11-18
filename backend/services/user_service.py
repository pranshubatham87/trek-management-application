import json
import re

from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload
from werkzeug.security import generate_password_hash

from config.database import db
from models.models import Booking, Trek, User
from config.config import Config
from sys_cache.redis import Add, Delete, Get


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


def book_trek(user_id, trek_id):
    try:
        user = _get_active_user(user_id)
        if not user:
            return {"message": "Active user not found", "status_code": 404}

        trek = Trek.query.filter_by(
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

        slot_update = db.session.execute(
            update(Trek)
            .where(
                Trek.id == trek_id,
                Trek.status == 'approved',
                Trek.activity_status == 'open',
                Trek.is_deleted.is_(False),
                Trek.available_slots > 0,
            )
            .values(available_slots=Trek.available_slots - 1)
        )
        if slot_update.rowcount != 1:
            db.session.rollback()
            return {"message": "No slots are currently available", "status_code": 409}

        next_slot_number = (db.session.query(func.max(Booking.slot_number)).scalar() or 0) + 1
        booking = Booking(
            slot_number=next_slot_number,
            user_id=user_id,
            trek_id=trek_id,
            status='confirmed',
        )
        db.session.add(booking)
        db.session.commit()
        Delete('user:available_treks')
        return {
            "message": "Trek booked successfully",
            "status_code": 201,
            "booking_id": booking.id,
            "slot_number": booking.slot_number,
        }
    except IntegrityError:
        db.session.rollback()
        return {"message": "Booking conflicts with an existing booking", "status_code": 409}
    except Exception as e:
        db.session.rollback()
        return {"message": f"Error booking trek: {str(e)}", "status_code": 500}


def cancel_booking(booking_id, user_id):
    try:
        booking = Booking.query.filter_by(
            id=booking_id,
            user_id=user_id,
            is_deleted=False,
        ).first()
        if not booking:
            return {"message": "Booking not found", "status_code": 404}

        current_status = booking.status.lower()
        if current_status == 'cancelled':
            return {"message": "Booking is already cancelled", "status_code": 200}
        if current_status not in ('pending', 'confirmed'):
            return {"message": "Booking cannot be cancelled", "status_code": 400}

        trek = booking.trek
        if trek.activity_status in ('started', 'completed'):
            return {"message": "Booking cannot be cancelled after the trek has started", "status_code": 400}

        booking.status = 'cancelled'
        trek.available_slots = min(trek.available_slots + 1, trek.total_slots)
        db.session.commit()
        Delete('user:available_treks')
        return {"message": "Booking cancelled successfully", "status_code": 200}
    except Exception as e:
        db.session.rollback()
        return {"message": f"Error cancelling booking: {str(e)}", "status_code": 500}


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
    except Exception as e:
        return {"message": f"Error fetching bookings: {str(e)}", "status_code": 500}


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

        cached_treks = Get('user:available_treks')
        if cached_treks:
            try:
                treks = json.loads(cached_treks)
            except (TypeError, json.JSONDecodeError):
                Delete('user:available_treks')
                treks = None
        else:
            treks = None

        if treks is None:
            treks = [
                _serialize_trek(trek)
                for trek in Trek.query.filter_by(
                    status='approved',
                    activity_status='open',
                    is_deleted=False,
                ).filter(Trek.available_slots > 0).order_by(Trek.start_date, Trek.id).all()
            ]
            Add('user:available_treks', json.dumps(treks), min(Config.TTL, 30))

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
    except Exception as e:
        return {"message": f"Error fetching treks: {str(e)}", "status_code": 500}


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
    user = _get_active_user(user_id)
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
    except IntegrityError:
        db.session.rollback()
        return {"message": "Username, email, or contact number already exists", "status_code": 409}
    except Exception as e:
        db.session.rollback()
        return {"message": f"Error updating profile: {str(e)}", "status_code": 500}
    return {"message": "Profile updated successfully", "status_code": 200}


def simulate_booking_payment(user_id, booking_id):
    booking = Booking.query.filter_by(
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

    booking.payment_status = 'paid'
    try:
        db.session.commit()
    except Exception as error:
        db.session.rollback()
        return {"message": f"Payment simulation failed: {error}", "status_code": 500}
    return {
        "message": "Demo payment completed successfully",
        "status_code": 200,
        "booking_id": booking.id,
        "payment_status": booking.payment_status,
    }
