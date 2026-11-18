from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity

from services.staff_service import (
    list_trek_participants,
    remove_trek_slots,
    staff_dashboard,
    toggle_trek_status,
    update_participant_status,
    update_trek_slots,
    view_trek,
)
from utils.rbac import role_required


staff_bp = Blueprint('staff', __name__)


def _respond(result):
    return jsonify(result), result.get('status_code', 200)


def _staff_id():
    return int(get_jwt_identity())


def _json_payload(required_fields):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return None, "A JSON object is required"
    missing = [field for field in required_fields if payload.get(field) is None]
    if missing:
        return None, f"Missing fields: {', '.join(missing)}"
    return payload, None


@staff_bp.get('/dashboard')
@role_required('staff')
def dashboard():
    return _respond(staff_dashboard(_staff_id()))


@staff_bp.get('/treks')
@role_required('staff')
def assigned_treks():
    return _respond(staff_dashboard(_staff_id()))


@staff_bp.get('/treks/<int:trek_id>')
@role_required('staff')
def trek_details(trek_id):
    return _respond(view_trek(_staff_id(), trek_id))


@staff_bp.get('/treks/<int:trek_id>/participants')
@role_required('staff')
def trek_participants(trek_id):
    return _respond(list_trek_participants(_staff_id(), trek_id))


@staff_bp.patch('/treks/<int:trek_id>/slots')
@role_required('staff')
def change_trek_slots(trek_id):
    payload, error = _json_payload(('additional_slots',))
    if error:
        return jsonify(error=error), 400
    return _respond(update_trek_slots(trek_id, _staff_id(), payload['additional_slots']))


@staff_bp.patch('/treks/<int:trek_id>/slots/remove')
@role_required('staff')
def remove_trek_slot_count(trek_id):
    payload, error = _json_payload(('slots_to_remove',))
    if error:
        return jsonify(error=error), 400
    return _respond(remove_trek_slots(trek_id, _staff_id(), payload['slots_to_remove']))


@staff_bp.patch('/treks/<int:trek_id>/status')
@role_required('staff')
def change_trek_status(trek_id):
    payload, error = _json_payload(('status',))
    if error:
        return jsonify(error=error), 400
    return _respond(toggle_trek_status(trek_id, _staff_id(), payload['status']))


@staff_bp.patch('/treks/<int:trek_id>/participants/<int:booking_id>')
@role_required('staff')
def change_participant_status(trek_id, booking_id):
    payload, error = _json_payload(('status',))
    if error:
        return jsonify(error=error), 400
    return _respond(update_participant_status(
        booking_id,
        _staff_id(),
        payload['status'],
        trek_id,
    ))