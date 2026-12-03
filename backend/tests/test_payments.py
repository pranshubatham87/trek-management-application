import hashlib
import hmac
import json
from datetime import date

from config.database import db
from models.models import Payment, Trek


def login_trekker(client):
    return client.post('/api/login', json={
        'email': 'trekker@example.com',
        'password': 'password123',
    })


def test_payment_webhook_signature_and_duplicate_delivery(client, users, trek, app):
    assert login_trekker(client).status_code == 200
    booking_response = client.post(f'/user/treks/{trek}/book')
    assert booking_response.status_code == 201
    booking_id = booking_response.get_json()['booking_id']

    payment_response = client.post(
        f'/api/payments/sandbox/bookings/{booking_id}/payment',
        headers={'Idempotency-Key': 'payment-test-1'},
    )
    assert payment_response.status_code == 201
    payment_id = payment_response.get_json()['payment_id']

    body = (
        '{"event_id":"evt-1","event_type":"payment.succeeded",'
        f'"payment_id":"{payment_id}"}}'
    ).encode()
    secret = app.config['PAYMENT_WEBHOOK_SECRET'].encode()
    signature = hmac.new(secret, body, hashlib.sha256).hexdigest()

    first = client.post(
        '/api/payments/webhook',
        data=body,
        content_type='application/json',
        headers={'X-Payment-Signature': signature},
    )
    second = client.post(
        '/api/payments/webhook',
        data=body,
        content_type='application/json',
        headers={'X-Payment-Signature': signature},
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.get_json()['message'] == 'Webhook already processed'


def _send_webhook(client, app, event_id, event_type, payment_id):
    body = json.dumps({
        'event_id': event_id,
        'event_type': event_type,
        'payment_id': payment_id,
    }, separators=(',', ':')).encode()
    secret = app.config['PAYMENT_WEBHOOK_SECRET'].encode()
    signature = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return client.post(
        '/api/payments/webhook',
        data=body,
        content_type='application/json',
        headers={'X-Payment-Signature': signature},
    )


def test_payment_idempotency_key_cannot_be_reused_across_bookings(client, users, trek, app):
    assert login_trekker(client).status_code == 200
    with app.app_context():
        other_trek = Trek(
            trek_name='Payment Peak',
            location='Payment Valley',
            difficulty='Easy',
            duration_days=2,
            available_slots=1,
            total_slots=1,
            start_date=date(2027, 3, 1),
            end_date=date(2027, 3, 3),
            description='Payment test trek',
            status='approved',
            activity_status='open',
        )
        db.session.add(other_trek)
        db.session.commit()
        other_trek_id = other_trek.id

    booking_one = client.post(f'/user/treks/{trek}/book').get_json()['booking_id']
    booking_two = client.post(f'/user/treks/{other_trek_id}/book').get_json()['booking_id']
    payment_one = client.post(
        f'/api/payments/sandbox/bookings/{booking_one}/payment',
        headers={'Idempotency-Key': 'shared-payment-key'},
    )
    payment_two = client.post(
        f'/api/payments/sandbox/bookings/{booking_two}/payment',
        headers={'Idempotency-Key': 'shared-payment-key'},
    )

    assert payment_one.status_code == 201
    assert payment_two.status_code == 409
    with app.app_context():
        assert Payment.query.count() == 1


def test_failed_payment_cannot_regress_to_paid_from_late_webhook(client, users, trek, app):
    assert login_trekker(client).status_code == 200
    booking_id = client.post(f'/user/treks/{trek}/book').get_json()['booking_id']
    payment = client.post(
        f'/api/payments/sandbox/bookings/{booking_id}/payment',
        headers={'Idempotency-Key': 'terminal-payment'},
    )
    payment_id = payment.get_json()['payment_id']

    failed = _send_webhook(client, app, 'evt-failed', 'payment.failed', payment_id)
    late_success = _send_webhook(client, app, 'evt-late-success', 'payment.succeeded', payment_id)
    reused_event = _send_webhook(client, app, 'evt-failed', 'payment.failed', 'another-payment')

    assert failed.status_code == 200
    assert late_success.status_code == 409
    assert reused_event.status_code == 409
    with app.app_context():
        assert Payment.query.one().status == 'failed'
