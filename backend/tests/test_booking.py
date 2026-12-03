from datetime import date

from config.database import db
from models.models import Booking, IdempotencyRecord, OutboxEvent, Trek


def login_trekker(client):
    return client.post('/api/login', json={
        'email': 'trekker@example.com',
        'password': 'password123',
    })


def test_booking_is_atomic_and_idempotent(client, users, trek, app):
    assert login_trekker(client).status_code == 200

    first = client.post(
        f'/user/treks/{trek}/book',
        headers={'Idempotency-Key': 'booking-test-1'},
    )
    second = client.post(
        f'/user/treks/{trek}/book',
        headers={'Idempotency-Key': 'booking-test-1'},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.get_json()['booking_id'] == second.get_json()['booking_id']
    with app.app_context():
        assert Booking.query.count() == 1
        assert IdempotencyRecord.query.count() == 1
        assert OutboxEvent.query.count() == 1


def test_booking_idempotency_key_cannot_be_reused_for_another_trek(client, users, trek, app):
    assert login_trekker(client).status_code == 200
    with app.app_context():
        other_trek = Trek(
            trek_name='Second Peak',
            location='Second Valley',
            difficulty='Medium',
            duration_days=3,
            available_slots=1,
            total_slots=1,
            start_date=date(2027, 2, 1),
            end_date=date(2027, 2, 4),
            description='Another test trek',
            status='approved',
            activity_status='open',
        )
        db.session.add(other_trek)
        db.session.commit()
        other_trek_id = other_trek.id

    first = client.post(
        f'/user/treks/{trek}/book',
        headers={'Idempotency-Key': 'same-key'},
    )
    second = client.post(
        f'/user/treks/{other_trek_id}/book',
        headers={'Idempotency-Key': 'same-key'},
    )

    assert first.status_code == 201
    assert second.status_code == 409
    with app.app_context():
        assert Booking.query.count() == 1
        assert db.session.get(Trek, other_trek_id).available_slots == 1
        assert OutboxEvent.query.count() == 1


def test_repeated_cancellation_releases_inventory_once(client, users, trek, app):
    assert login_trekker(client).status_code == 200
    booked = client.post(f'/user/treks/{trek}/book')
    booking_id = booked.get_json()['booking_id']

    first = client.post(f'/user/bookings/{booking_id}/cancel')
    second = client.post(f'/user/bookings/{booking_id}/cancel')

    assert first.status_code == 200
    assert second.status_code == 200
    with app.app_context():
        assert db.session.get(Trek, trek).available_slots == 1
        assert db.session.get(Booking, booking_id).status == 'cancelled'
        assert OutboxEvent.query.filter_by(event_type='send_booking_cancellation_email').count() == 1


def test_staff_cancellation_updates_inventory_and_outbox_atomically(client, users, trek, app):
    assert login_trekker(client).status_code == 200
    booked = client.post(f'/user/treks/{trek}/book')
    booking_id = booked.get_json()['booking_id']
    with app.app_context():
        db.session.get(Trek, trek).assigned_staff_id = users['staff']
        db.session.commit()

    staff_login = client.post('/api/login', json={
        'email': 'staff@example.com',
        'password': 'password123',
    })
    assert staff_login.status_code == 200
    response = client.patch(
        f'/staff/treks/{trek}/participants/{booking_id}',
        json={'status': 'cancelled'},
    )

    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(Trek, trek).available_slots == 1
        assert db.session.get(Booking, booking_id).status == 'cancelled'
        assert OutboxEvent.query.filter_by(event_type='send_booking_cancellation_email').count() == 1
