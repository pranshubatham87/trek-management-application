from models.models import Booking, Trek, User
from sys_cache.redis import Delete
from config.database import db
from sqlalchemy import func
from sqlalchemy.orm import joinedload


def _get_assigned_trek(staff_id, trek_id):
    staff = User.query.filter_by(
        id=staff_id,
        role='staff',
        is_active=True,
        is_deleted=False,
        is_blacklist=False,
    ).first()
    if not staff:
        return None, {"message": "Staff not found or inactive", "status_code": 404}

    trek = Trek.query.filter_by(
        id=trek_id,
        assigned_staff_id=staff_id,
        is_deleted=False,
    ).first()
    if not trek:
        return None, {"message": "Assigned trek not found", "status_code": 404}
    return trek, None


def _participant_bookings(trek_id):
    return Booking.query.options(
        joinedload(Booking.user),
    ).filter(
        Booking.trek_id == trek_id,
        Booking.is_deleted.is_(False),
        func.lower(Booking.status).in_(('pending', 'confirmed')),
        Booking.user.has(User.is_deleted.is_(False)),
    ).order_by(Booking.id).all()


def _serialize_participant(booking):
    return {
        'booking_id': booking.id,
        'user_id': booking.user.id,
        'name': booking.user.fullname,
        'email': booking.user.email,
        'contact_no': booking.user.contact_no,
        'status': booking.status.lower(),
        'booking_date': booking.booking_date.isoformat(),
    }


def staff_dashboard(staff_id):
    """Get staff dashboard with assigned treks"""
    try:
        staff = User.query.filter_by(
            id=staff_id,
            role='staff',
            is_active=True,
            is_deleted=False,
            is_blacklist=False,
        ).first()
        if not staff:
            return {"message": "Staff not found or inactive", "status_code": 404}

        assigned_treks = Trek.query.filter_by(
            assigned_staff_id=staff_id,
            is_deleted=False,
        ).order_by(Trek.id).all()
        trek_ids = [trek.id for trek in assigned_treks]
        participant_counts = {}
        if trek_ids:
            participant_counts = dict(
                db.session.query(Booking.trek_id, func.count(func.distinct(Booking.user_id)))
                .join(Booking.user)
                .filter(
                    Booking.trek_id.in_(trek_ids),
                    Booking.is_deleted.is_(False),
                    func.lower(Booking.status).in_(('pending', 'confirmed')),
                    User.is_deleted.is_(False),
                )
                .group_by(Booking.trek_id)
                .all()
            )
        return {
            "message": "Dashboard fetched successfully",
            "status_code": 200,
            "assigned_treks": len(assigned_treks),
            "treks": [
                {
                    'id': trek.id,
                    'name': trek.trek_name,
                    'location': trek.location,
                    'status': trek.activity_status,
                    'available_slots': trek.available_slots,
                    'total_slots': trek.total_slots,
                    'start_date': trek.start_date.isoformat(),
                    'registered_users': participant_counts.get(trek.id, 0),
                } for trek in assigned_treks
            ]
        }
    except Exception as e:
        return {"message": f"Error fetching dashboard: {str(e)}", "status_code": 500}


def view_trek(staff_id, trek_id=None):
    """View full details of an assigned trek"""
    try:
        staff = User.query.filter_by(
            id=staff_id,
            role='staff',
            is_active=True,
            is_deleted=False,
            is_blacklist=False,
        ).first()
        if not staff:
            return {"message": "Staff not found or inactive", "status_code": 404}

        trek_query = Trek.query.filter_by(assigned_staff_id=staff.id, is_deleted=False)
        if trek_id is not None:
            trek_query = trek_query.filter_by(id=trek_id)
        trek = trek_query.order_by(Trek.id).first()
        if not trek:
            return {"message": "Assigned trek not found", "status_code": 404}

        bookings = _participant_bookings(trek.id)
        return {
            "message": "Trek details fetched successfully",
            "status_code": 200,
            "trek": {
                'id': trek.id,
                'name': trek.trek_name,
                'location': trek.location,
                'difficulty': trek.difficulty,
                'duration': trek.duration_days,
                'status': trek.activity_status,
                'available_slots': trek.available_slots,
                'total_slots': trek.total_slots,
                'start_date': trek.start_date.isoformat(),
                'end_date': trek.end_date.isoformat(),
                'description': trek.description
            },
            "bookings_count": len(bookings),
            "bookings": [_serialize_participant(booking) for booking in bookings]
        }
    except Exception as e:
        return {"message": f"Error fetching trek details: {str(e)}", "status_code": 500}


def list_trek_participants(staff_id, trek_id):
    try:
        trek, error = _get_assigned_trek(staff_id, trek_id)
        if error:
            return error
        participants = _participant_bookings(trek.id)
        return {
            "message": "Participants fetched successfully",
            "status_code": 200,
            "trek_id": trek.id,
            "total": len(participants),
            "participants": [_serialize_participant(booking) for booking in participants],
        }
    except Exception as e:
        return {"message": f"Error fetching participants: {str(e)}", "status_code": 500}


def update_trek_slots(trek_id, staff_id, additional_slots):
    """Update available slots for a trek"""
    try:
        trek, error = _get_assigned_trek(staff_id, trek_id)
        if error:
            return error
        if trek.activity_status in ('started', 'completed'):
            return {"message": "Slots cannot be changed after the trek has started", "status_code": 400}

        try:
            additional_slots = int(additional_slots)
        except (TypeError, ValueError):
            return {"message": "Additional slots must be an integer", "status_code": 400}
        if additional_slots <= 0:
            return {"message": "Additional slots must be positive", "status_code": 400}

        trek.available_slots += additional_slots
        trek.total_slots += additional_slots
        db.session.commit()
        Delete('user:available_treks')

        return {
            "message": "Trek slots updated successfully",
            "status_code": 200,
            "new_available_slots": trek.available_slots,
            "new_total_slots": trek.total_slots
        }
    except Exception as e:
        db.session.rollback()
        return {"message": f"Error updating slots: {str(e)}", "status_code": 500}


def remove_trek_slots(trek_id, staff_id, slots_to_remove):
    try:
        trek, error = _get_assigned_trek(staff_id, trek_id)
        if error:
            return error
        if trek.activity_status in ('started', 'completed'):
            return {"message": "Slots cannot be changed after the trek has started", "status_code": 400}

        try:
            slots_to_remove = int(slots_to_remove)
        except (TypeError, ValueError):
            return {"message": "Slots to remove must be an integer", "status_code": 400}
        if slots_to_remove <= 0:
            return {"message": "Slots to remove must be positive", "status_code": 400}
        if slots_to_remove > trek.available_slots:
            return {
                "message": f"Cannot remove more than {trek.available_slots} unbooked slots",
                "status_code": 400,
            }

        occupied_slots = Booking.query.filter(
            Booking.trek_id == trek.id,
            Booking.is_deleted.is_(False),
            func.lower(Booking.status) != 'cancelled',
        ).count()
        if trek.total_slots - slots_to_remove < occupied_slots:
            return {"message": "Slot total cannot be reduced below registered participants", "status_code": 400}

        trek.available_slots -= slots_to_remove
        trek.total_slots -= slots_to_remove
        db.session.commit()
        Delete('user:available_treks')
        return {
            "message": "Trek slots removed successfully",
            "status_code": 200,
            "new_available_slots": trek.available_slots,
            "new_total_slots": trek.total_slots,
        }
    except Exception as e:
        db.session.rollback()
        return {"message": f"Error removing slots: {str(e)}", "status_code": 500}


def toggle_trek_status(trek_id, staff_id, new_status):
    try:
        trek, error = _get_assigned_trek(staff_id, trek_id)
        if error:
            return error

        new_status = str(new_status or '').strip().lower()
        allowed_transitions = {
            'open': {'closed', 'started'},
            'closed': {'open'},
            'started': {'completed'},
            'completed': set(),
        }
        if new_status not in allowed_transitions:
            return {"message": "Status must be open, closed, started, or completed", "status_code": 400}

        old_status = trek.activity_status
        if new_status == old_status:
            return {
                "message": "Trek already has this status",
                "status_code": 200,
                "trek_id": trek.id,
                "new_status": old_status,
            }
        if new_status not in allowed_transitions.get(old_status, set()):
            return {"message": f"Cannot change trek status from {old_status} to {new_status}", "status_code": 400}
        if new_status == 'completed':
            confirmed_participants = Booking.query.filter(
                Booking.trek_id == trek.id,
                Booking.is_deleted.is_(False),
                func.lower(Booking.status) == 'confirmed',
            ).count()
            if confirmed_participants < 1:
                return {
                    "message": "At least one confirmed participant is required to complete the trek",
                    "status_code": 400,
                }

        trek.activity_status = new_status
        if new_status == 'completed':
            Booking.query.filter(
                Booking.trek_id == trek.id,
                Booking.is_deleted.is_(False),
                func.lower(Booking.status) == 'confirmed',
            ).update({Booking.status: 'completed'}, synchronize_session=False)
        db.session.commit()
        Delete('user:available_treks')

        return {
            "message": f"Trek status updated from {old_status} to {new_status}",
            "status_code": 200,
            "trek_id": trek.id,
            "new_status": trek.activity_status
        }
    except Exception as e:
        db.session.rollback()
        return {"message": f"Error updating trek status: {str(e)}", "status_code": 500}


def update_participant_status(booking_id, staff_id, new_status, trek_id=None):
    try:
        booking = Booking.query.filter_by(id=booking_id, is_deleted=False).first()
        if not booking:
            return {"message": "Participant booking not found", "status_code": 404}
        if trek_id is not None and booking.trek_id != trek_id:
            return {"message": "Booking does not belong to this trek", "status_code": 404}

        trek, error = _get_assigned_trek(staff_id, booking.trek_id)
        if error:
            return {"message": "Booking is not for a trek assigned to this staff member", "status_code": 403}
        if trek.activity_status in ('started', 'completed'):
            return {"message": "Participants cannot be changed after the trek has started", "status_code": 400}

        new_status = str(new_status or '').strip().lower()
        if new_status not in ('confirmed', 'cancelled'):
            return {"message": "Participant status must be confirmed or cancelled", "status_code": 400}

        current_status = booking.status.lower()
        if current_status == 'cancelled' and new_status != 'cancelled':
            return {"message": "Cancelled bookings cannot be reactivated", "status_code": 400}
        if current_status == new_status:
            return {"message": "Participant already has this status", "status_code": 200}

        if new_status == 'cancelled':
            booking.status = 'cancelled'
            trek.available_slots = min(trek.available_slots + 1, trek.total_slots)
        else:
            booking.status = 'confirmed'

        db.session.commit()
        if new_status == 'cancelled':
            Delete('user:available_treks')
        return {
            "message": "Participant status updated successfully",
            "status_code": 200,
            "booking_id": booking.id,
            "status": booking.status,
        }
    except Exception as e:
        db.session.rollback()
        return {"message": f"Error updating participant: {str(e)}", "status_code": 500}

