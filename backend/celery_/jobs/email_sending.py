from os.path import basename

from flask import current_app
from flask_mail import Message

from ..celery_config import celery, mail

@celery.task(name='send_password_reset_otp')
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


@celery.task(name='send_trek_reminder')
def send_trek_reminder(email, fullname, trek_name, location, start_date, description):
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
    mail.send(message)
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