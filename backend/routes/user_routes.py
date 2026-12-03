import logging
import os
import uuid

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import get_jwt_identity
from werkzeug.utils import secure_filename

from config.database import db
from models.models import ExportJob
from services.user_service import (
    book_trek,
    cancel_booking,
    get_available_treks,
    get_user_bookings,
    get_user_profile,
    simulate_booking_payment,
    update_profile,
    user_dashboard,
)

from utils.rbac import role_required
from limiter import limiter
from utils.telemetry import BOOKING_ATTEMPTS


user_bp = Blueprint('user', __name__)
logger = logging.getLogger(__name__)


def _respond(result):
    return jsonify(result), result.get('status_code', 200)


def _user_id():
    return int(get_jwt_identity())


@user_bp.get('/dashboard')
@role_required('trekker')
def dashboard():
    return _respond(user_dashboard(_user_id()))


@user_bp.get('/treks')
@role_required('trekker')
def available_treks():
    return _respond(get_available_treks(
        location=request.args.get('location'),
        difficulty=request.args.get('difficulty'),
        search=request.args.get('q'),
        min_duration=request.args.get('min_duration'),
        max_duration=request.args.get('max_duration'),
    ))


@user_bp.post('/treks/<int:trek_id>/book')
@role_required('trekker')
@limiter.limit('10 per minute')
def book(trek_id):
    idempotency_key = request.headers.get('Idempotency-Key')
    if idempotency_key:
        idempotency_key = idempotency_key.strip()
        if not idempotency_key:
            return jsonify(error='Idempotency-Key cannot be empty'), 400
        if len(idempotency_key) > 255:
            return jsonify(error='Idempotency-Key is too long'), 400
    result = book_trek(_user_id(), trek_id, idempotency_key)
    status = result.get('status_code', 200)
    BOOKING_ATTEMPTS.labels('success' if status < 300 else 'conflict' if status == 409 else 'rejected' if status < 500 else 'error').inc()
    logger.info('booking attempt', extra={'trek_id': trek_id, 'status_code': status})
    return _respond(result)


@user_bp.get('/bookings')
@role_required('trekker')
def booking_history():
    return _respond(get_user_bookings(_user_id()))


@user_bp.get('/bookings/export')
@role_required('trekker')
def export_booking_history():
    from celery_.jobs.booking_history import generate_user_booking_history

    job = ExportJob(id=uuid.uuid4().hex, user_id=_user_id(), status='queued')
    db.session.add(job)
    db.session.commit()
    try:
        generate_user_booking_history.delay(job.user_id, job.id)
    except Exception:
        logger.exception('Unable to queue booking export for user %s', job.user_id)
        job.status = 'failed'
        job.error = 'Unable to queue booking history export'
        db.session.commit()
        return jsonify(message=job.error, status_code=503), 503

    return jsonify(job_id=job.id, status=job.status, message='Booking history export queued'), 202


@user_bp.get('/bookings/export/<job_id>')
@role_required('trekker')
def booking_history_export_status(job_id):
    job = ExportJob.query.filter_by(id=job_id, user_id=_user_id()).first()
    if not job:
        return jsonify(message='Export job not found', status_code=404), 404
    return jsonify(
        job_id=job.id,
        status=job.status,
        error=job.error,
        download_url=f'/user/bookings/export/{job.id}/download' if job.status == 'completed' else None,
    )


@user_bp.get('/bookings/export/<job_id>/download')
@role_required('trekker')
def download_booking_history(job_id):
    job = ExportJob.query.filter_by(id=job_id, user_id=_user_id(), status='completed').first()
    if not job or not job.file_path or not os.path.isfile(job.file_path):
        return jsonify(message='Completed export file not found', status_code=404), 404
    return send_file(
        job.file_path,
        mimetype='text/csv',
        as_attachment=True,
        download_name=secure_filename(f'booking_history_{job.id}.csv'),
    )


@user_bp.post('/bookings/<int:booking_id>/cancel')
@role_required('trekker')
def cancel(booking_id):
    return _respond(cancel_booking(booking_id, _user_id()))


@user_bp.post('/bookings/<int:booking_id>/simulate-payment')
@role_required('trekker')
def simulate_payment(booking_id):
    return _respond(simulate_booking_payment(_user_id(), booking_id))


@user_bp.get('/profile')
@role_required('trekker')
def profile():
    return _respond(get_user_profile(_user_id()))


@user_bp.patch('/profile')
@role_required('trekker')
def edit_profile():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(message='A JSON object is required', status_code=400), 400
    return _respond(update_profile(_user_id(), body))
