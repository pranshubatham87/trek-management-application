import logging
import uuid
from datetime import datetime, timedelta
from models.models import Booking, OutboxEvent, StaffProfile, Trek, User
from config.database import db
from config.config import Config
from werkzeug.security import check_password_hash, generate_password_hash
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.orm import joinedload
from .auth_services import register_user
from sys_cache.redis import DeleteCache, GetOrSetJSON
from utils.request_context import current_request_id, current_user_id


logger = logging.getLogger(__name__)


DASHBOARD_CACHE_KEY = 'admin:dashboard:data'
GET_ALL_USERS = 'all_user:data'
GET_ALL_STAFF = 'all_staff:data'
GET_ALL_TREK = "all_trek:data"


def invalidate_admin_dashboard_cache(key):
    return DeleteCache(key)


def _invalidate_admin_caches():
    for key in (DASHBOARD_CACHE_KEY, GET_ALL_USERS, GET_ALL_STAFF, GET_ALL_TREK, 'user:available_treks'):
        DeleteCache(key)


def _lock_user_bookings_and_treks(user_id):
    initial_bookings = Booking.query.filter_by(
        user_id=user_id,
        is_deleted=False,
    ).order_by(Booking.trek_id, Booking.id).all()
    pending_trek_ids = sorted({
        booking.trek_id
        for booking in initial_bookings
        if booking.status.lower() == 'pending'
    })
    treks = {
        trek.id: trek
        for trek in Trek.query.filter(Trek.id.in_(pending_trek_ids))
        .order_by(Trek.id)
        .with_for_update()
        .all()
    } if pending_trek_ids else {}
    bookings = Booking.query.filter_by(
        user_id=user_id,
        is_deleted=False,
    ).order_by(Booking.trek_id, Booking.id).with_for_update().all()
    return bookings, treks


def _cancel_pending_bookings(user, bookings, treks):
    for booking in bookings:
        if booking.status.lower() != 'pending':
            continue
        trek = treks.get(booking.trek_id)
        if not trek or trek.available_slots >= trek.total_slots:
            return False
        booking.status = 'cancelled'
        trek.available_slots += 1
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
                'user_id': current_user_id.get(),
            },
        ))
    return True


def _load_public_statistics():
    today = datetime.utcnow().date()
    month = today.replace(day=1)
    months = []
    for _ in range(6):
        months.append(month)
        month = (month.replace(day=28) - timedelta(days=28)).replace(day=1)
    months.reverse()

    bookings_by_month = []
    for month_start in months:
        month_end = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        total = Booking.query.join(Trek, Booking.trek_id == Trek.id).join(User, Booking.user_id == User.id).filter(
            Booking.booking_date >= datetime.combine(month_start, datetime.min.time()),
            Booking.booking_date < datetime.combine(month_end, datetime.min.time()),
            func.lower(Booking.status).in_(('confirmed', 'completed')),
            Booking.is_deleted.is_(False),
            Trek.is_deleted.is_(False),
            Trek.status == 'approved',
            User.is_deleted.is_(False),
        ).count()
        bookings_by_month.append({
            'month': month_start.strftime('%b %Y'),
            'bookings': total,
        })

    popular_treks = (
        db.session.query(Trek.trek_name, func.count(Booking.id).label('participants'))
        .join(Booking, Booking.trek_id == Trek.id)
        .join(User, Booking.user_id == User.id)
        .filter(
            Trek.is_deleted.is_(False),
            Trek.status == 'approved',
            Booking.is_deleted.is_(False),
            func.lower(Booking.status).in_(('confirmed', 'completed')),
            User.is_deleted.is_(False),
        )
        .group_by(Trek.id, Trek.trek_name)
        .order_by(func.count(Booking.id).desc(), Trek.trek_name)
        .limit(5)
        .all()
    )
    return {
        'total_treks': Trek.query.filter_by(is_deleted=False, status='approved').count(),
        'completed_treks': Trek.query.filter_by(
            is_deleted=False,
            status='approved',
            activity_status='completed',
        ).count(),
        'total_participants': db.session.query(func.count(func.distinct(Booking.user_id)))
        .join(Trek, Booking.trek_id == Trek.id)
        .join(User, Booking.user_id == User.id)
        .filter(
            Booking.is_deleted.is_(False),
            func.lower(Booking.status).in_(('confirmed', 'completed')),
            Trek.is_deleted.is_(False),
            Trek.status == 'approved',
            User.is_deleted.is_(False),
        ).scalar() or 0,
        'bookings_by_month': bookings_by_month,
        'popular_treks': [
            {'name': name, 'participants': count}
            for name, count in popular_treks
        ],
    }


def get_public_statistics():
    return GetOrSetJSON(
        'public:statistics',
        _load_public_statistics,
        60,
        Config.CACHE_TTL_JITTER,
    )


def _serialize_user_record(user):
    return {
        "id": user.id,
        "username": user.username,
        "fullname": user.fullname,
        "email": user.email,
        "contact_no": user.contact_no,
        "role": user.role,
        "is_active": user.is_active,
        "is_blacklist": user.is_blacklist,
    }


def _serialize_trek_record(trek):
    return {
        "id": trek.id,
        "name": trek.trek_name,
        "location": trek.location,
        "difficulty": trek.difficulty,
        "duration_days": trek.duration_days,
        "end_date": trek.end_date.isoformat(),
        "description": trek.description,
        "status": trek.status,
        "activity_status": trek.activity_status,
        "available_slots": trek.available_slots,
        "total_slots": trek.total_slots,
        "start_date": trek.start_date.isoformat(),
        "staff_id": trek.assigned_staff_id,
        "staff_name": trek.assigned_staff.fullname if trek.assigned_staff else None,
    }

def get_admin_dashboard_data():
    return GetOrSetJSON(
        DASHBOARD_CACHE_KEY,
        lambda: {
            "message": "Admin dashboard data retrieved successfully",
            "status_code": 200,
            "total_treks": Trek.query.filter_by(is_deleted=False).count(),
            "total_users": User.query.filter_by(role='trekker', is_deleted=False).count(),
            "total_staff": User.query.filter_by(role='staff', is_deleted=False).count(),
            "total_bookings": Booking.query.filter_by(is_deleted=False).count(),
        },
        Config.ADMIN_DASHBOARD_TTL,
        Config.CACHE_TTL_JITTER,
    )


# User
def Add_user(data):
    try:
        user_data = dict(data)
        user_data['role'] = 'trekker'
        result = register_user(user_data)
        if result.get('status_code', 500) >= 400:
            return result
        _invalidate_admin_caches()
        result['message'] = "User added successfully"
        return result
    except Exception:
        db.session.rollback()
        logger.exception('Admin user creation failed')
        return {
            "message": "Unable to add user right now.",
            "status_code": 500
        }

def Update_user(user_id, data):
    user = User.query.with_for_update().filter_by(id=user_id, is_deleted=False).first()
    if not user:
        return {"message": "User not found", "status_code": 404}
    if user.role == 'admin':
        return {"message": "The pre-existing admin account cannot be modified here", "status_code": 403}

    changed_fields = []
    comparable_fields = ('username', 'fullname', 'email', 'contact_no', 'role')

    for field in comparable_fields:
        if field not in data:
            continue

        value = str(data[field]).strip()
        if not value:
            return {"message": f"{field} cannot be empty", "status_code": 400}
        if field == 'role':
            value = value.lower()
            if value not in ('trekker', 'staff'):
                return {"message": "Role must be trekker or staff", "status_code": 400}
        if getattr(user, field) != value:
            setattr(user, field, value)
            changed_fields.append(field)

    if 'password' in data:
        password = str(data['password'])
        if not password:
            return {"message": "password cannot be empty", "status_code": 400}
        if not check_password_hash(user.password, password):
            user.password = generate_password_hash(password)
            changed_fields.append('password')


    if not changed_fields:
        return {
            "message": "No changes detected",
            "status_code": 200,
            "changed_fields": []
        }

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {
            "message": "Username, email, or contact number already exists",
            "status_code": 409
        }
    except StaleDataError:
        db.session.rollback()
        return {"message": "User changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('User update failed for user %s', user_id)
        return {"message": "Unable to update user right now.", "status_code": 503}

    _invalidate_admin_caches()
    return {
        "message": "User updated successfully",
        "status_code": 200,
        "changed_fields": changed_fields,
        "user_id": user.id
    }

def delete_user(user_id):
    user = User.query.with_for_update().filter_by(id=user_id, is_deleted=False, role='trekker').first()
    if not user:
        return {"message": "User not found", "status_code": 404}
    bookings, treks = _lock_user_bookings_and_treks(user_id)
    if any(booking.status.lower() == 'confirmed' for booking in bookings):
        return {"message": "Cannot delete user with existing bookings", "status_code": 400}
    if not _cancel_pending_bookings(user, bookings, treks):
        db.session.rollback()
        return {"message": "Booking inventory is inconsistent; user deletion was cancelled", "status_code": 409}
    user.is_deleted = True
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "User or booking changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('User deletion failed for user %s', user_id)
        return {"message": "User deletion failed", "status_code": 500}
    _invalidate_admin_caches()
    return {
        "message": "User deleted successfully",
        "status_code": 200
    }

def get_user(user_id=None):
    if user_id:
        user = User.query.filter_by(id=user_id, role='trekker', is_deleted=False).first()
        if not user:
            return {
                "message" : "User is not found!",
                "status_code" : 400
            }
        return {
            "message" : "User found successfully",
            "status_code" : 200,
            "user" : _serialize_user_record(user)
        }
    return GetOrSetJSON(
        GET_ALL_USERS,
        lambda: {
            "message": "All users retrieved successfully",
            "status_code": 200,
            "all_users": [
                _serialize_user_record(user)
                for user in User.query.filter_by(role='trekker', is_deleted=False).all()
            ],
        },
        Config.ALL_USER_TTL,
        Config.CACHE_TTL_JITTER,
    )


# Staff

def Add_staff(data):
    try:
        staff_data = dict(data)
        staff_data['role'] = 'staff'
        result = register_user(staff_data, allow_staff=True, commit=False)
        if result.get('status_code', 500) < 400:
            staff = User.query.filter_by(id=result.get('user_id'), role='staff').first()
            if not staff:
                db.session.rollback()
                return {"message": "Unable to complete staff creation", "status_code": 500}
            staff.is_active = True
            if not staff.staff_profile:
                staff.staff_profile = StaffProfile()
            db.session.commit()
            _invalidate_admin_caches()
            result['message'] = "Staff added successfully"
        return result
    except Exception:
        db.session.rollback()
        logger.exception('Admin staff creation failed')
        return {
            "message": "Unable to add staff right now.",
            "status_code": 500
        }

def update_staff(user_id, data):
    staff = User.query.filter_by(id=user_id, role='staff', is_deleted=False).first()
    if not staff:
        return {"message": "Staff not found", "status_code": 404}
    staff_data = dict(data)
    staff_data.pop('role', None)
    result = Update_user(user_id, staff_data)
    if result.get('status_code') == 200:
        result['message'] = "Staff updated successfully"
    return result
    
def delete_staff(staff_id):
    staff = User.query.with_for_update().filter_by(id=staff_id, role='staff', is_deleted=False).first()
    if not staff:
        return {"message": "Staff not found", "status_code": 404}
    assigned_treks = Trek.query.filter_by(
        assigned_staff_id=staff_id,
        is_deleted=False,
    ).order_by(Trek.id).with_for_update().all()
    if any(trek.status == 'approved' and trek.activity_status == 'open' for trek in assigned_treks):
        return {"message": "Staff is assigned to an active trek", "status_code": 400}
    for trek in assigned_treks:
        trek.assigned_staff_id = None
    staff.is_deleted = True
    staff.is_active = False
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Staff or trek changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Staff deletion failed for staff %s', staff_id)
        return {"message": "Staff deletion failed", "status_code": 500}
    _invalidate_admin_caches()
    return {"message": "Staff deleted successfully", "status_code": 200}

def get_staff(user_id=None):
    if user_id:
        staff = User.query.filter_by(id=user_id, role='staff', is_deleted=False).first()
        if not staff:
            return {
                "message" : "Staff is not found!",
                "status_code" : 404
            }
        return {
            "message" : "Staff fetched successfully",
            "status_code" : 200,
            "staff" : _serialize_user_record(staff)
        }
    def load_staff():
        all_staff = User.query.filter_by(role='staff', is_deleted=False).all()
        if not all_staff:
            return {"message": "Staffs not found!", "status_code": 404}
        return {
            "message": "All staff retrieved successfully",
            "status_code": 200,
            "all_staff": [_serialize_user_record(staff) for staff in all_staff],
        }

    return GetOrSetJSON(
        GET_ALL_STAFF,
        load_staff,
        Config.ALL_STAFF_TTL,
        Config.CACHE_TTL_JITTER,
    )

def assign_staff(trek_id, staff_id):
    try:
        staff = User.query.with_for_update().filter_by(id=staff_id, role='staff', is_deleted=False).first()
        if not staff:
            return {"message": "Staff member not found", "status_code": 404}

        if staff.is_blacklist:
            return {"message": "Staff is blacklisted", "status_code": 400}

        if not staff.is_active:
            return {"message": "Staff is not active", "status_code": 400}

        trek = Trek.query.with_for_update().filter_by(id=trek_id, is_deleted=False).first()
        if not trek:
            return {"message": "Trek not found", "status_code": 404}

        if trek.assigned_staff_id and trek.assigned_staff_id != staff_id:
            return {"message": "Another staff is already assigned", "status_code": 400}

        trek.assigned_staff_id = staff_id
        trek.status = 'approved'
        trek.activity_status = 'open'
        db.session.commit()
        _invalidate_admin_caches()

        return {
            "message": f"Staff {staff.fullname} assigned to trek successfully",
            "status_code": 200,
            "trek_id": trek.id,
            "staff_id": staff.id
        }
    except Exception:
        db.session.rollback()
        logger.exception('Staff assignment failed for trek %s', trek_id)
        return {"message": "Unable to assign staff right now.", "status_code": 503}

def unassign_staff(trek_id):
    try:
        trek = Trek.query.with_for_update().filter_by(id=trek_id, is_deleted=False).first()
        if not trek:
            return {"message": "Trek not found", "status_code": 404}
        if trek.assigned_staff_id is None:
            return {"message": "No staff member is assigned to this trek", "status_code": 200}

        trek.assigned_staff_id = None
        db.session.commit()
        _invalidate_admin_caches()
        return {"message": "Staff assignment removed successfully", "status_code": 200}
    except Exception:
        db.session.rollback()
        logger.exception('Staff unassignment failed for trek %s', trek_id)
        return {"message": "Unable to remove staff assignment right now.", "status_code": 503}

def approve_staff(staff_id):
    staff = User.query.with_for_update().filter_by(id=staff_id, role='staff', is_deleted=False).first()
    if not staff:
        return {"message": "Staff registration request not found", "status_code": 404}
    if staff.is_blacklist:
        return {"message": "Blacklisted staff cannot be approved", "status_code": 400}
    if staff.is_active:
        return {"message": "Staff is already approved", "status_code": 200}
    staff.is_active = True
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Staff changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Staff approval failed for staff %s', staff_id)
        return {"message": "Staff approval failed", "status_code": 500}
    _invalidate_admin_caches()
    return {"message": "Staff registration approved", "status_code": 200, "staff_id": staff.id}


def search_admin_entities(query, entity_type=None):
    """Search users, staff, and treks by exact ID or partial name."""
    query = str(query or '').strip()
    entity_type = str(entity_type or '').strip().lower()
    valid_types = {'users', 'staff', 'treks'}
    if not query:
        return {"message": "Search query is required", "status_code": 400}
    if entity_type and entity_type not in valid_types:
        return {"message": "entity_type must be users, staff, or treks", "status_code": 400}

    results = {}
    numeric_id = int(query) if query.isdigit() else None
    if not entity_type or entity_type in ('users', 'staff'):
        roles = ('trekker',) if entity_type == 'users' else ('staff',) if entity_type == 'staff' else ('trekker', 'staff')
        user_query = User.query.filter(User.is_deleted.is_(False), User.role.in_(roles))
        user_query = user_query.filter(
            or_(
                User.username.ilike(f'%{query}%'),
                User.fullname.ilike(f'%{query}%'),
                User.email.ilike(f'%{query}%'),
                User.id == numeric_id if numeric_id is not None else User.id == -1,
            )
        )
        matched_users = user_query.order_by(User.id).all()
        if entity_type == 'users':
            results['users'] = [_serialize_user_record(user) for user in matched_users]
        elif entity_type == 'staff':
            results['staff'] = [_serialize_user_record(user) for user in matched_users]
        else:
            results['users'] = [_serialize_user_record(user) for user in matched_users if user.role == 'trekker']
            results['staff'] = [_serialize_user_record(user) for user in matched_users if user.role == 'staff']
    if not entity_type or entity_type == 'treks':
        trek_query = Trek.query.filter(Trek.is_deleted.is_(False))
        trek_query = trek_query.filter(
            or_(
                Trek.trek_name.ilike(f'%{query}%'),
                Trek.location.ilike(f'%{query}%'),
                Trek.id == numeric_id if numeric_id is not None else Trek.id == -1,
            )
        )
        results['treks'] = [_serialize_trek_record(trek) for trek in trek_query.order_by(Trek.id).all()]
    return {"message": "Search completed", "status_code": 200, "results": results}


# Trek
def get_all_treks():
    try:
        def load_treks():
            treks = Trek.query.filter_by(is_deleted=False).order_by(Trek.id).all()
            if not treks:
                return {"message": "Treks not found!", "status_code": 404}
            return {
                "message": "Treks fetched successfully",
                "status_code": 200,
                "total": len(treks),
                "treks": [_serialize_trek_record(trek) for trek in treks],
            }

        return GetOrSetJSON(
            GET_ALL_TREK,
            load_treks,
            Config.ALL_TREK_TTL,
            Config.CACHE_TTL_JITTER,
        )
    except Exception:
        logger.exception('Admin trek query failed')
        return {
            "message": "Unable to fetch treks right now.",
            "status_code": 500
        }

def add_trek(body):
    """Add a new trek"""
    try:
        trek_name = body.get('trek_name')
        location = body.get('location')
        difficulty = body.get('difficulty')
        try:
            duration_days = int(body.get('duration_days'))
            total_slots = int(body.get('total_slots'))
            available_slots = int(body.get('available_slots', total_slots))
        except (TypeError, ValueError):
            return {"message": "Duration and slot counts must be integers", "status_code": 400}
        start_date_str = body.get('start_date')
        end_date_str = body.get('end_date')
        description = body.get('description')

        if not all([trek_name, location, difficulty, start_date_str, end_date_str, description]):
            return {"message": "All fields are required", "status_code": 400}

        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        except ValueError:
            return {"message": "Invalid date format. Use YYYY-MM-DD", "status_code": 400}

        if end_date <= start_date:
            return {"message": "End date must be after start date", "status_code": 400}

        if duration_days <= 0 or duration_days > 365:
            return {"message": "Duration must be between 1 and 365 days", "status_code": 400}

        if total_slots <= 0 or available_slots < 0 or available_slots > total_slots:
            return {"message": "Invalid slot configuration", "status_code": 400}

        existing_trek = Trek.query.filter_by(trek_name=trek_name, is_deleted=False).first()
        if existing_trek:
            return {"message": "Trek with this name already exists", "status_code": 409}

        new_trek = Trek(
            trek_name=trek_name,
            location=location,
            difficulty=difficulty,
            duration_days=duration_days,
            available_slots=available_slots,
            total_slots=total_slots,
            start_date=start_date,
            end_date=end_date,
            description=description,
            status='pending',
            activity_status='closed'
        )

        db.session.add(new_trek)
        db.session.commit()
        _invalidate_admin_caches()

        return {"message": "Trek added successfully", "status_code": 201, "trek_id": new_trek.id}
    except IntegrityError:
        db.session.rollback()
        return {"message": "A trek with this name already exists", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Trek creation failed')
        return {"message": "Unable to add trek right now.", "status_code": 503}

def edit_trek(trek_id, body):
    """Edit an existing trek"""
    try:
        trek = Trek.query.with_for_update().filter_by(id=trek_id, is_deleted=False).first()
        if not trek:
            return {"message": "Trek not found", "status_code": 404}

        if 'available_slots' in body:
            return {"message": "Cannot update available slots directly", "status_code": 400}

        for field in ('trek_name', 'location', 'difficulty', 'description'):
            if field in body:
                value = str(body[field]).strip()
                if not value:
                    return {"message": f"{field} cannot be empty", "status_code": 400}
                setattr(trek, field, value)
        if 'duration_days' in body:
            try:
                trek.duration_days = int(body['duration_days'])
            except (TypeError, ValueError):
                return {"message": "duration_days must be an integer", "status_code": 400}
            if not 1 <= trek.duration_days <= 365:
                return {"message": "Duration must be between 1 and 365 days", "status_code": 400}
        if 'start_date' in body or 'end_date' in body:
            try:
                start_date = datetime.strptime(body.get('start_date', trek.start_date.isoformat()), '%Y-%m-%d').date()
                end_date = datetime.strptime(body.get('end_date', trek.end_date.isoformat()), '%Y-%m-%d').date()
            except (TypeError, ValueError):
                return {"message": "Invalid date format. Use YYYY-MM-DD", "status_code": 400}
            if end_date <= start_date:
                return {"message": "End date must be after start date", "status_code": 400}
            trek.start_date = start_date
            trek.end_date = end_date
        if 'total_slots' in body:
            try:
                total_slots = int(body['total_slots'])
            except (TypeError, ValueError):
                return {"message": "total_slots must be an integer", "status_code": 400}
            if total_slots <= 0:
                return {"message": "total_slots must be positive", "status_code": 400}
            occupied_slots = Booking.query.filter(
                Booking.trek_id == trek.id,
                Booking.is_deleted.is_(False),
                Booking.status != 'cancelled',
            ).count()
            if total_slots < occupied_slots:
                return {"message": "total_slots cannot be less than the number of active bookings", "status_code": 400}
            trek.total_slots = total_slots
            trek.available_slots = total_slots - occupied_slots

        db.session.commit()
        _invalidate_admin_caches()
        return {"message": "Trek updated successfully", "status_code": 200, "trek_id": trek.id}
    except IntegrityError:
        db.session.rollback()
        return {"message": "A trek with this name already exists", "status_code": 409}
    except StaleDataError:
        db.session.rollback()
        return {"message": "Trek changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Trek update failed for trek %s', trek_id)
        return {"message": "Unable to update trek right now.", "status_code": 503}

def delete_trek(trek_id):
    try:
        trek = Trek.query.with_for_update().filter_by(id=trek_id, is_deleted=False).first()
        if not trek:
            return {
                "message": "Trek not found",
                "status_code": 404
            }
        
        active_bookings = Booking.query.filter(
            Booking.trek_id == trek_id,
            Booking.is_deleted.is_(False),
            Booking.status != 'cancelled',
        ).count()
        if active_bookings:
            return {
                "message" : "Only empty trek can be deleted",
                "status_code" : 400
            }
        
        trek.is_deleted = True
        db.session.commit()
        _invalidate_admin_caches()
        
        return {
            "message": "Trek deleted successfully",
            "status_code": 200
        }
    except Exception:
        db.session.rollback()
        logger.exception('Trek deletion failed for trek %s', trek_id)
        return {
            "message": "Unable to delete trek right now.",
            "status_code": 500
        }

def approve_trek(trek_id):
    trek = Trek.query.with_for_update().filter_by(id=trek_id, status='pending', is_deleted=False).first()
    if not trek:
        return {"message": "Pending trek not found", "status_code": 404}
    if trek.end_date <= trek.start_date or not 1 <= trek.duration_days <= 365:
        return {"message": "Trek dates or duration are invalid", "status_code": 400}
    if trek.total_slots <= 0 or not 0 <= trek.available_slots <= trek.total_slots:
        return {"message": "Invalid slot configuration", "status_code": 400}
    trek.status = 'approved'
    trek.activity_status = 'open'
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Trek changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Trek approval failed for trek %s', trek_id)
        return {"message": "Trek approval failed", "status_code": 500}
    _invalidate_admin_caches()
    return {"message": "Trek approved successfully", "status_code": 200}

# Bookings
def view_all_bookings():
    all_bookings = Booking.query.options(
        joinedload(Booking.user),
        joinedload(Booking.trek),
    ).filter_by(is_deleted=False).order_by(Booking.id).all()
    return {
        "message" : "Booking fetched successfully!",
        "status_code" : 200,
        "total": len(all_bookings),
        "bookings" : [
            {
                "id": booking.id,
                "user_id": booking.user_id,
                "user_name": booking.user.fullname,
                "trek_id": booking.trek_id,
                "trek_name": booking.trek.trek_name,
                "slot_number": booking.slot_number,
                "status": booking.status,
                "payment_status": booking.payment_status,
                "booking_date": booking.booking_date.isoformat(),
            }
            for booking in all_bookings
        ]
    }

def blacklist_user(user_id):
    user = User.query.with_for_update().filter_by(id=user_id, is_deleted=False).first()
    if not user:
        return {
            "message" : "User is not found!",
            "status_code" : 404
        }
    if user.role not in ('trekker', 'staff'):
        return {"message": "Only users and staff can be blacklisted", "status_code": 400}
    if user.is_blacklist:
        return {
            "message" : "User is already blacklisted!",
            "status_code" : 200
        }
    if user.role == 'trekker':
        bookings, treks = _lock_user_bookings_and_treks(user_id)
        if any(booking.status.lower() == 'confirmed' for booking in bookings):
            return {"message": "User has confirmed bookings and cannot be blacklisted", "status_code": 400}
        if not _cancel_pending_bookings(user, bookings, treks):
            db.session.rollback()
            return {"message": "Booking inventory is inconsistent; blacklisting was cancelled", "status_code": 409}
    elif user.role == 'staff':
        assigned_treks = Trek.query.filter_by(
            assigned_staff_id=user_id,
            is_deleted=False,
        ).order_by(Trek.id).with_for_update().all()
        if any(trek.status == 'approved' and trek.activity_status == 'open' for trek in assigned_treks):
            return {"message": "Staff is assigned to an active trek", "status_code": 400}
        for trek in assigned_treks:
            trek.assigned_staff_id = None
    user.is_blacklist = True
    user.is_active = False
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Account changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Account blacklisting failed for user %s', user_id)
        return {"message": "User blacklisting failed", "status_code": 500}
    _invalidate_admin_caches()
    return {
        "message" : "User is blacklisted successfully",
        "status_code" : 200
    }


def unblacklist_user(user_id):
    user = User.query.with_for_update().filter_by(id=user_id, is_deleted=False).first()
    if not user:
        return {"message": "User not found", "status_code": 404}
    if user.role not in ('trekker', 'staff'):
        return {"message": "Only users and staff can be removed from the blacklist", "status_code": 400}
    if not user.is_blacklist:
        return {"message": "User is not blacklisted", "status_code": 400}

    user.is_blacklist = False
    user.is_active = True
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Account changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Account unblacklisting failed for user %s', user_id)
        return {"message": "Unable to remove user from the blacklist", "status_code": 500}
    _invalidate_admin_caches()
    return {"message": "User removed from the blacklist and activated", "status_code": 200}


def deactivate_user(user_id):
    user = User.query.with_for_update().filter_by(id=user_id, is_deleted=False).first()
    if not user:
        return {"message": "User not found", "status_code": 404}
    if user.role == 'admin':
        return {"message": "The pre-existing admin account cannot be deactivated", "status_code": 403}
    if user.role == 'trekker':
        bookings, treks = _lock_user_bookings_and_treks(user_id)
        if any(booking.status.lower() == 'confirmed' for booking in bookings):
            return {"message": "Cannot deactivate a user with confirmed bookings", "status_code": 400}
        if not _cancel_pending_bookings(user, bookings, treks):
            db.session.rollback()
            return {"message": "Booking inventory is inconsistent; deactivation was cancelled", "status_code": 409}
    elif user.role == 'staff':
        assigned_treks = Trek.query.filter_by(
            assigned_staff_id=user_id,
            is_deleted=False,
        ).order_by(Trek.id).with_for_update().all()
        if any(trek.status == 'approved' and trek.activity_status == 'open' for trek in assigned_treks):
            return {"message": "Cannot deactivate staff assigned to an active trek", "status_code": 400}
        for trek in assigned_treks:
            trek.assigned_staff_id = None
    user.is_active = False
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Account changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Account deactivation failed for user %s', user_id)
        return {"message": "Account deactivation failed", "status_code": 500}
    _invalidate_admin_caches()
    return {
        "message" : "Account deactivated successfully",
        "status_code" : 200
    }

def activate_user(user_id):
    user = User.query.with_for_update().filter_by(id=user_id, is_deleted=False).first()
    if not user:
        return {"message": "User not found", "status_code": 404}
    if user.role == 'admin':
        return {"message": "The pre-existing admin account cannot be changed here", "status_code": 403}
    if user.is_active:
        return {"message": "User is already active", "status_code": 200}
    if user.is_blacklist:
        return {"message": "Blacklisted user cannot be activated", "status_code": 400}
    user.is_active = True
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Account changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Account activation failed for user %s', user_id)
        return {"message": "Unable to activate account right now", "status_code": 503}
    _invalidate_admin_caches()
    return {
        "message" : "User is activated successfully",
        "status_code" : 200
    }

def cancel_booking(id):
    booking_ref = Booking.query.filter_by(id=id, is_deleted=False).first()
    if not booking_ref:
        return {"message": "Booking not found", "status_code": 404}
    try:
        trek = Trek.query.with_for_update().filter_by(id=booking_ref.trek_id).first()
        booking = Booking.query.with_for_update().filter_by(id=id, is_deleted=False).first()
        if not booking:
            return {"message": "Booking not found", "status_code": 404}
        if booking.status.lower() == 'confirmed':
            return {"message": "Confirmed bookings cannot be cancelled here", "status_code": 400}
        if booking.status.lower() == 'cancelled':
            return {"message": "Booking is already cancelled", "status_code": 200}
        if booking.status.lower() != 'pending' or not trek:
            return {"message": "Booking cannot be cancelled", "status_code": 409}
        if trek.available_slots >= trek.total_slots:
            db.session.rollback()
            return {"message": "Trek inventory is inconsistent; cancellation was rejected", "status_code": 409}

        booking.status = 'cancelled'
        trek.available_slots += 1
        booking_user = User.query.filter_by(id=booking.user_id).first()
        if booking_user:
            db.session.add(OutboxEvent(
                id=uuid.uuid4().hex,
                event_type='send_booking_cancellation_email',
                payload={
                    'args': [
                        booking_user.email,
                        booking_user.fullname,
                        booking.id,
                        trek.trek_name,
                        trek.location,
                        trek.start_date.isoformat(),
                    ],
                    'request_id': current_request_id.get(),
                    'user_id': current_user_id.get(),
                },
            ))
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        return {"message": "Booking changed concurrently; refresh and retry", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('Admin booking cancellation failed for booking %s', id)
        return {"message": "Unable to cancel booking right now", "status_code": 503}
    DeleteCache('user:available_treks')
    return {"message": "Booking cancelled successfully", "status_code": 200}