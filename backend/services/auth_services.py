import time
import uuid
import logging
import re

from flask_jwt_extended import create_access_token, create_refresh_token
from werkzeug.security import check_password_hash, generate_password_hash
from config.database import db
from models.models import User
from sqlalchemy.exc import IntegrityError
from utils.supportors import generate_OTP
from sys_cache.redis import (
    Add,
    Delete,
    Get,
    GetStrict,
    Consume,
    SetIfAbsent,
    Take,
)
from config.config import Config

logger = logging.getLogger(__name__)

def serialize_user(user):
    return {
        'id': user.id,
        'username': user.username,
        'fullname': user.fullname,
        'email': user.email,
        'contact_no': user.contact_no,
        'role': user.role.lower(),
    }


# User
def register_user(data, allow_staff=False, commit=True):
    if not isinstance(data, dict):
        return {"message": "A registration object is required.", "status_code": 400}
    data = dict(data)
    for field in ('username', 'fullname', 'email', 'password', 'contact_no'):
        if data.get(field) is None:
            return {
                "message": "Missing required registration fields.",
                "status_code": 400,
            }
        data[field] = str(data[field]).strip()

    data['role'] = str(data.get('role') or '').strip().lower()
    allowed_roles = ['trekker', 'staff'] if allow_staff else ['trekker']
    if data['role'] not in allowed_roles:
        return {
            "message": "Only trekkers can self-register.",
            "status_code": 400
        }
    if len(data['password']) < 8:
        return {
            "message": "Password must contain at least 8 characters.",
            "status_code": 400
        }
    if not data['username'] or not data['fullname'] or not data['email'] or not data['contact_no']:
        return {
            "message": "Missing required fields. Please provide username, fullname, email, password, and contact_no.",
            "status_code": 400
        }
    data['email'] = data['email'].strip().lower()
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', data['email']):
        return {"message": "Invalid email format.", "status_code": 400}
    if not re.fullmatch(r'\+?[0-9]{7,15}', data['contact_no']):
        return {"message": "Invalid contact number.", "status_code": 400}
    is_existing_user = User.query.filter(
        (User.username == data['username'])
        | (User.email == data['email'])
        | (User.contact_no == data['contact_no'])
    ).first()
    if is_existing_user:
        return {
            "message": "User already exists.",
            "status_code": 409
        }

    hashed_password = generate_password_hash(data['password'])
    new_user = User(
        username=data['username'],
        fullname=data['fullname'],
        email=data['email'],
        contact_no=data['contact_no'],
        password=hashed_password,
        role=data['role'].lower(),
        is_active=data['role'].lower() != 'staff',
    )
    db.session.add(new_user)
    try:
        db.session.flush()
        if commit:
            db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {"message": "Username, email, or contact number already exists.", "status_code": 409}
    except Exception:
        db.session.rollback()
        logger.exception('User registration persistence failed')
        return {"message": "Unable to register right now.", "status_code": 500}

    return {
        "message": (
            "registration has been successful, Needs admin approval"
            if new_user.role == 'staff'
            else "registration has been successful"
        ),
        "status_code": 201,
        "user_id": new_user.id,
    }

def login_user(data):
    email = str(data.get('email', '')).strip().lower()
    user = User.query.filter_by(email=email, is_deleted=False).first()
    if not user or not check_password_hash(user.password, data['password']):
        raise ValueError('Invalid email or password')
    if user.is_blacklist or not user.is_active:
        raise ValueError('Invalid email or password')
    access_token = create_access_token(identity=str(user.id))
    refresh_token = create_refresh_token(identity=str(user.id))
    return user, access_token, refresh_token


def forget_password(data):
    email = data.get('email', '').strip().lower()
    user = User.query.filter_by(email=email, is_deleted=False).first()
    if not user:
        raise ValueError('Email not found')

    for _ in range(5):
        otp = generate_OTP()
        stored = SetIfAbsent(f'password_reset:{otp}', str(user.id), Config.TTL)
        if stored is None:
            raise RuntimeError('Unable to create password reset request')
        if stored:
            break
    else:
        raise RuntimeError('Unable to create password reset request')
    
    try:
        from celery_.jobs.email_sending import send_password_reset_otp
        task = send_password_reset_otp.delay(user.email, user.username, otp)
    except Exception as exc:
        raise RuntimeError('Unable to queue password reset email') from exc

    return {'message': 'Password reset OTP sent', 'task_id': task.id}
    

def reset_password(data):
    otp = data.get('otp', '').strip()
    new_password = data.get('new_password', '')
    confirm_password = data.get('confirm_password', '')

    if not otp or not new_password or not confirm_password:
        raise ValueError('OTP, and both password fields are required')
    if len(otp) != 6 or not otp.isdigit():
        raise ValueError('OTP must contain exactly 6 digits')
    if len(new_password) < 8:
        raise ValueError('Password must contain at least 8 characters')
    if new_password != confirm_password:
        raise ValueError('Passwords do not match')

    user_id = Take(f'password_reset:{otp}')
    if not user_id or not str(user_id).isdigit():
        raise ValueError('Invalid or expired OTP')
    
    user = User.query.filter_by(id=int(user_id), is_deleted=False).first()
    if not user:
        raise ValueError('Invalid password reset request')
    user.password = generate_password_hash(new_password)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception('Password reset database update failed')
        raise RuntimeError('Unable to reset password right now')
    return {'message': 'Password reset successfully'}

def refresh_tokens(identity):
    return (
        create_access_token(identity=str(identity)),
        create_refresh_token(identity=str(identity)),
    )



# blacklist token using redis
def configure_jwt(jwt):
    # Callback function to check if a JWT exists in the redis blocklist
    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(_jwt_header, jwt_payload):
        return is_token_revoked(jwt_payload)

    @jwt.revoked_token_loader
    def revoked_token(_jwt_header, _jwt_payload):
        return {'error': 'Token has been revoked'}, 401

def revoke_token(token_claims):
    jti = token_claims.get('jti')
    expires_at = token_claims.get('exp')
    if not jti or not expires_at:
        return False

    ttl = max(1, int(expires_at - time.time()))
    return Add(f'jwt:blocklist:{jti}', '1', ttl)


def consume_refresh_token(token_claims):
    jti = token_claims.get('jti')
    expires_at = token_claims.get('exp')
    if not jti or not expires_at:
        return False
    ttl = max(1, int(expires_at - time.time()))
    return Consume(f'jwt:refresh-consumed:{jti}', ttl)

def is_token_revoked(token_claims):
    jti = token_claims.get('jti')
    if not jti:
        return True
    try:
        return bool(GetStrict(f'jwt:blocklist:{jti}'))
    except Exception:
        logger.exception('Unable to verify JWT revocation state')
        return True


