import time
import uuid

from flask_jwt_extended import create_access_token, create_refresh_token
from werkzeug.security import check_password_hash, generate_password_hash
from config.database import db
from models.models import User
from sqlalchemy.exc import IntegrityError
from utils.supportors import generate_OTP
from sys_cache.redis import (
    Add,
    Delete,
    Get
)
from config.config import Config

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
def register_user(data, allow_staff=False):
    allowed_roles = ['trekker', 'staff'] if allow_staff else ['trekker']
    if data['role'].lower() not in allowed_roles:
        return {
            "message": "Only trekkers can self-register.",
            "status_code": 400
        }
    if len(data['password']) < 8:
        return {
            "message": "Password must contain at least 8 characters.",
            "status_code": 400
        }
    if not data.get('username') or not data.get('fullname') or not data.get('email') or not data.get('password') or not data.get('contact_no'):
        return {
            "message": "Missing required fields. Please provide username, fullname, email, password, and contact_no.",
            "status_code": 400
        }
    is_existing_user = User.query.filter((User.username == data['username']) | (User.email == data['email']) | (User.contact_no == data['contact_no'])).first()
    if is_existing_user:
        return {
            "message": "User already exists.",
            "status_code": 400
        }
        
    hashed_password = generate_password_hash(data['password'])
    if data.get('role') != "staff":
        new_user = User(
            username=data['username'],
            fullname=data['fullname'],
            email=data['email'],
            contact_no=data['contact_no'],
            password=hashed_password, 
            role=data.get('role'),
            is_active=True
        )
        db.session.add(new_user)
        db.session.commit()
        return {
            "message": "registration has been successful",
            "status_code": 200,
            "user_id": new_user.id
        }
    else:
        new_user = User(
            username=data['username'],
            fullname=data['fullname'],
            email=data['email'],
            contact_no=data['contact_no'],
            password=hashed_password, 
            role=data.get('role'),
            is_active=False
        )
        db.session.add(new_user)
        db.session.commit()
        return {
            "message": "registration has been successful, Needs admin approval",
            "status_code": 200,
            "user_id": new_user.id
        }
    

def login_user(data):
    user = User.query.filter_by(email=data['email'], is_deleted=False).first()
    if not user or not check_password_hash(user.password, data['password']):
        raise ValueError('Invalid email or password')
    if user.is_blacklist or not user.is_active:
        raise ValueError('Account is unavailable')
    access_token = create_access_token(identity=str(user.id))
    refresh_token = create_refresh_token(identity=str(user.id))
    return user, access_token, refresh_token


def forget_password(data):
    email = data.get('email', '').strip().lower()
    user = User.query.filter_by(email=email, is_deleted=False).first()
    if not user:
        raise ValueError('Email not found')

    otp = generate_OTP()
    key = f'password_reset:{otp}'
    if not Add(key, str(user.id), Config.TTL):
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

    user_id = Get(f'password_reset:{otp}')
    if not user_id or not str(user_id).isdigit():
        raise ValueError('Invalid or expired OTP')
    
    user = User.query.filter_by(id=int(user_id), is_deleted=False).first()
    if not user:
        raise ValueError('Invalid password reset request')
    Delete(f'password_reset:{otp}')
    user.password = generate_password_hash(new_password)
    db.session.commit()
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

def is_token_revoked(token_claims):
    jti = token_claims.get('jti')
    return bool(jti and Get(f'jwt:blocklist:{jti}'))


