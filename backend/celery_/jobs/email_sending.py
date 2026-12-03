from os.path import basename
import uuid

from flask import current_app
from flask_mail import Message

from ..celery_config import celery, mail
from sys_cache.redis import Add, Delete, Get, ReleaseIfToken, SetIfAbsent

@celery.task(
    name='send_password_reset_otp',
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={'max_retries': 5},
)
def send_password_reset_otp(email, username, otp):
    message = Message(
        subject='Password Reset OTP',
        recipients=[email],
        body=(
            f'Hi {username},\n\n'
            f'Your password reset OTP is: {otp}\n'
            f'This OTP is valid for {current_app.config["TTL"] // 60} minutes.\n\n'
            'Please do not share this OTP with anyone.'
        ),
        sender=current_app.config['MAIL_DEFAULT_SENDER'],
    )
    mail.send(message)
    return {'status': 'sent', 'email': email}


@celery.task(
    name='send_trek_reminder',
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={'max_retries': 5},
)
def send_trek_reminder(email, fullname, trek_name, location, start_date, description, delivery_key):
    key = f'email:{delivery_key}'
    lock_key = f'{key}:sending'
    if Get(key) == 'sent':
        return {'status': 'duplicate', 'email': email}
    lock_token = uuid.uuid4().hex
    acquired = SetIfAbsent(lock_key, lock_token, 60)
    if acquired is None:
        raise RuntimeError('Email deduplication store is unavailable')
    if not acquired:
        if Get(key) == 'sent':
            return {'status': 'duplicate', 'email': email}
        raise RuntimeError('A duplicate email delivery is already in progress')

    message = Message(
        subject=f'Reminder: {trek_name} starts tomorrow',
        recipients=[email],
        body=(
            f'Hi {fullname},\n\n'
            f'Your trek {trek_name} in {location} starts on {start_date}.\n\n'
            f'{description}\n'
        ),
        sender=current_app.config['MAIL_DEFAULT_SENDER'],
    )
    try:
        mail.send(message)
    except Exception:
        ReleaseIfToken(lock_key, lock_token)
        raise
    if not Add(key, 'sent', 7 * 24 * 3600):
        ReleaseIfToken(lock_key, lock_token)
        raise RuntimeError('Unable to record email delivery')
    ReleaseIfToken(lock_key, lock_token)
    return {'status': 'sent', 'email': email}


@celery.task(
    name='send_booking_confirmation_email',
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={'max_retries': 5},
)
def send_booking_confirmation_email(email, fullname, booking_id, trek_name, location, start_date, slot_number):
    key = f'email:booking-confirmation:{booking_id}'
    lock_key = f'{key}:sending'
    if Get(key) == 'sent':
        return {'status': 'duplicate', 'email': email}
    lock_token = uuid.uuid4().hex
    acquired = SetIfAbsent(lock_key, lock_token, 60)
    if acquired is None:
        raise RuntimeError('Email deduplication store is unavailable')
    if not acquired:
        if Get(key) == 'sent':
            return {'status': 'duplicate', 'email': email}
        raise RuntimeError('A duplicate email delivery is already in progress')
    try:
        mail.send(_booking_confirmation_message(
            email,
            fullname,
            booking_id,
            trek_name,
            location,
            start_date,
            slot_number,
        ))
    except Exception:
        Delete(key)
        ReleaseIfToken(lock_key, lock_token)
        raise
    if not Add(key, 'sent', 7 * 24 * 3600):
        ReleaseIfToken(lock_key, lock_token)
        raise RuntimeError('Unable to record email delivery')
    ReleaseIfToken(lock_key, lock_token)
    return {'status': 'sent', 'email': email}


def _booking_confirmation_message(email, fullname, booking_id, trek_name, location, start_date, slot_number):
    message = Message(
        subject=f'Booking confirmed: {trek_name}',
        recipients=[email],
        body=(
            f'Hi {fullname},\n\n'
            'Your trek booking is confirmed.\n\n'
            f'Booking ID: {booking_id}\n'
            f'Trek: {trek_name}\n'
            f'Location: {location}\n'
            f'Start date: {start_date}\n'
            f'Slot number: {slot_number}\n'
        ),
        sender=current_app.config['MAIL_DEFAULT_SENDER'],
    )
    return message


@celery.task(
    name='send_booking_cancellation_email',
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={'max_retries': 5},
)
def send_booking_cancellation_email(email, fullname, booking_id, trek_name, location, start_date):
    key = f'email:booking-cancellation:{booking_id}'
    lock_key = f'{key}:sending'
    if Get(key) == 'sent':
        return {'status': 'duplicate', 'email': email}
    lock_token = uuid.uuid4().hex
    acquired = SetIfAbsent(lock_key, lock_token, 60)
    if acquired is None:
        raise RuntimeError('Email deduplication store is unavailable')
    if not acquired:
        if Get(key) == 'sent':
            return {'status': 'duplicate', 'email': email}
        raise RuntimeError('A duplicate email delivery is already in progress')
    try:
        message = Message(
            subject=f'Booking cancelled: {trek_name}',
            recipients=[email],
            body=(
                f'Hi {fullname},\n\n'
                'Your trek booking has been cancelled.\n\n'
                f'Booking ID: {booking_id}\n'
                f'Trek: {trek_name}\n'
                f'Location: {location}\n'
                f'Start date: {start_date}\n'
            ),
            sender=current_app.config['MAIL_DEFAULT_SENDER'],
        )
        mail.send(message)
    except Exception:
        Delete(key)
        ReleaseIfToken(lock_key, lock_token)
        raise
    if not Add(key, 'sent', 7 * 24 * 3600):
        ReleaseIfToken(lock_key, lock_token)
        raise RuntimeError('Unable to record email delivery')
    ReleaseIfToken(lock_key, lock_token)
    return {'status': 'sent', 'email': email}


@celery.task(name='send_monthly_report_email')
def send_monthly_report_email(email, fullname, file_path):
    message = Message(
        subject='Your monthly trekking activity report',
        recipients=[email],
        body=f'Hi {fullname},\n\nYour monthly trekking activity report is attached.',
        sender=current_app.config['MAIL_DEFAULT_SENDER'],
    )
    with open(file_path, 'rb') as report:
        message.attach(basename(file_path), 'text/html', report.read())
    mail.send(message)
    return {'status': 'sent', 'email': email}