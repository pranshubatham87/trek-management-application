import logging

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import get_jwt_identity
from utils.rbac import role_required
from services.admin_services import (
	Add_staff,
	Add_user,
	Update_user,
	activate_user,
	add_trek,
	approve_staff,
	approve_trek,
	assign_staff,
	blacklist_user,
	cancel_booking,
	deactivate_user,
	delete_staff,
	delete_trek,
	delete_user,
	edit_trek,
	get_admin_dashboard_data,
	get_all_treks,
	get_staff,
	get_user,
	invalidate_admin_dashboard_cache,
	search_admin_entities,
	unassign_staff,
	unblacklist_user,
	update_staff,
	view_all_bookings,
)

admin_bp = Blueprint('admin', __name__)
logger = logging.getLogger(__name__)


def _payload(required_fields=()):
	data = request.get_json(silent=True)
	if not isinstance(data, dict):
		return None, "A JSON object is required"
	missing = [field for field in required_fields if data.get(field) is None or str(data.get(field)).strip() == '']
	if missing:
		return None, f"Missing fields: {', '.join(missing)}"
	return data, None


def _respond(result):
	return jsonify(result), result.get('status_code', 200)


@admin_bp.get('/get-admin-dash-data')
@role_required('admin')
def admin_data():
	return _respond(get_admin_dashboard_data())


@admin_bp.post('/refresh-dashboard-cache')
@role_required('admin')
def refresh_dashboard_cache():
	invalidate_admin_dashboard_cache('admin:dashboard:data')
	return jsonify(message='Dashboard cache invalidated'), 200


@admin_bp.get('/monthly-report/export')
@role_required('admin')
def export_monthly_report():
	from celery_.jobs.monthly_report import generate_monthly_report

	task = generate_monthly_report.delay(int(get_jwt_identity()))
	try:
		result = task.get(timeout=120)
	except Exception:
		logger.exception('Monthly report export failed for admin %s', get_jwt_identity())
		return jsonify({
			'message': 'Monthly report export failed',
			'status_code': 500,
		}), 500

	if result.get('status_code') != 200 or 'file_path' not in result:
		return jsonify(result), result.get('status_code', 400)

	return send_file(
		result['file_path'],
		mimetype='text/html',
		as_attachment=True,
		download_name='monthly_report.html',
	)


@admin_bp.post('/add-user')
@role_required('admin')
def add_user():
	data, error = _payload(('username', 'fullname', 'email', 'password', 'contact_no'))
	if error:
		return jsonify(error=error), 400
	return _respond(Add_user(data))


@admin_bp.get('/get-user')
@role_required('admin')
def all_user():
	return _respond(get_user(request.args.get('id', type=int)))


@admin_bp.get('/single-user/<int:user_id>')
@role_required('admin')
def specific_user(user_id):
	return _respond(get_user(user_id))


@admin_bp.route('/update-user/<int:user_id>', methods=['PATCH', 'POST'])
@role_required('admin')
def modify_user(user_id):
	data, error = _payload()
	if error:
		return jsonify(error=error), 400
	return _respond(Update_user(user_id, data))


@admin_bp.route('/delete-user/<int:user_id>', methods=['DELETE', 'POST'])
@role_required('admin')
def remove_user(user_id):
	return _respond(delete_user(user_id))


@admin_bp.post('/add-staff')
@role_required('admin')
def add_staff():
	data, error = _payload(('username', 'fullname', 'email', 'password', 'contact_no'))
	if error:
		return jsonify(error=error), 400
	return _respond(Add_staff(data))


@admin_bp.get('/get-all-staff')
@role_required('admin')
def all_staff_data():
	return _respond(get_staff())


@admin_bp.get('/get-staff/<int:staff_id>')
@role_required('admin')
def specific_staff(staff_id):
	return _respond(get_staff(staff_id))


@admin_bp.route('/update-staff/<int:staff_id>', methods=['PATCH', 'POST'])
@role_required('admin')
def modify_staff(staff_id):
	data, error = _payload()
	if error:
		return jsonify(error=error), 400
	return _respond(update_staff(staff_id, data))


@admin_bp.route('/delete-staff/<int:staff_id>', methods=['DELETE', 'POST'])
@role_required('admin')
def remove_staff(staff_id):
	return _respond(delete_staff(staff_id))


@admin_bp.post('/approve-staff/<int:staff_id>')
@role_required('admin')
def approve_staff_registration(staff_id):
	return _respond(approve_staff(staff_id))


@admin_bp.get('/search')
@role_required('admin')
def search():
	return _respond(search_admin_entities(request.args.get('q'), request.args.get('type')))


@admin_bp.get('/treks')
@role_required('admin')
def all_treks():
	return _respond(get_all_treks())


@admin_bp.post('/treks')
@role_required('admin')
def create_trek():
	data, error = _payload(('trek_name', 'location', 'difficulty', 'duration_days', 'total_slots', 'start_date', 'end_date', 'description'))
	if error:
		return jsonify(error=error), 400
	return _respond(add_trek(data))


@admin_bp.put('/treks/<int:trek_id>')
@role_required('admin')
def update_trek(trek_id):
	data, error = _payload()
	if error:
		return jsonify(error=error), 400
	return _respond(edit_trek(trek_id, data))


@admin_bp.delete('/treks/<int:trek_id>')
@role_required('admin')
def remove_trek(trek_id):
	return _respond(delete_trek(trek_id))


@admin_bp.post('/treks/<int:trek_id>/approve')
@role_required('admin')
def approve_trek_request(trek_id):
	return _respond(approve_trek(trek_id))


@admin_bp.put('/treks/<int:trek_id>/staff/<int:staff_id>')
@role_required('admin')
def assign_trek_staff(trek_id, staff_id):
	return _respond(assign_staff(trek_id, staff_id))


@admin_bp.delete('/treks/<int:trek_id>/staff')
@role_required('admin')
def unassign_trek_staff(trek_id):
	return _respond(unassign_staff(trek_id))


@admin_bp.get('/bookings')
@role_required('admin')
def all_bookings():
	return _respond(view_all_bookings())


@admin_bp.post('/bookings/<int:booking_id>/cancel')
@role_required('admin')
def cancel_booking_request(booking_id):
	return _respond(cancel_booking(booking_id))


@admin_bp.post('/users/<int:user_id>/blacklist')
@role_required('admin')
def blacklist_account(user_id):
	return _respond(blacklist_user(user_id))


@admin_bp.post('/users/<int:user_id>/unblacklist')
@role_required('admin')
def unblacklist_account(user_id):
	return _respond(unblacklist_user(user_id))


@admin_bp.post('/users/<int:user_id>/deactivate')
@role_required('admin')
def deactivate_account(user_id):
	return _respond(deactivate_user(user_id))


@admin_bp.post('/users/<int:user_id>/activate')
@role_required('admin')
def activate_account(user_id):
	return _respond(activate_user(user_id))


