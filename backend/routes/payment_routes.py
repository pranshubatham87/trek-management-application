from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity
from utils.rbac import role_required

from services.payment_service import (
    create_sandbox_payment,
    process_sandbox_webhook,
    verify_webhook_signature,
)
from limiter import limiter


payment_bp = Blueprint('payments', __name__)


def respond(result):
    return jsonify(result), result.get('status_code', 200)


@payment_bp.post('/sandbox/bookings/<int:booking_id>/payment')
@role_required('trekker')
@limiter.limit('10 per minute')
def create_payment(booking_id):
    idempotency_key = request.headers.get('Idempotency-Key')
    if not idempotency_key:
        return jsonify(error='Idempotency-Key header is required'), 400
    idempotency_key = idempotency_key.strip()
    if not idempotency_key:
        return jsonify(error='Idempotency-Key cannot be empty'), 400
    if len(idempotency_key) > 255:
        return jsonify(error='Idempotency-Key is too long'), 400
    return respond(create_sandbox_payment(
        int(get_jwt_identity()),
        booking_id,
        idempotency_key,
    ))


@payment_bp.post('/webhook')
@limiter.limit('120 per minute')
def payment_webhook():
    if not verify_webhook_signature(
        request.get_data(),
        request.headers.get('X-Payment-Signature'),
    ):
        return jsonify(error='Invalid webhook signature'), 401

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error='A JSON object is required'), 400
    event_id = payload.get('event_id')
    event_type = payload.get('event_type')
    payment_id = payload.get('payment_id')
    if not all(isinstance(value, str) and value.strip() for value in (event_id, event_type, payment_id)):
        return jsonify(error='event_id, event_type, and payment_id are required'), 400
    if len(event_id) > 255 or len(payment_id) > 255:
        return jsonify(error='Webhook identifiers are too long'), 400
    result = process_sandbox_webhook(
        event_id.strip(),
        event_type.strip(),
        payment_id.strip(),
    )
    return respond(result)
