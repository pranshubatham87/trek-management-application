import logging

from flask import Blueprint, current_app, jsonify, request, make_response
from flask_jwt_extended import decode_token, get_jwt, get_jwt_identity, jwt_required, unset_jwt_cookies
from flask_jwt_extended.exceptions import JWTExtendedException
from services.auth_services import (
	forget_password,
	login_user,
	revoke_token,
	consume_refresh_token,
	register_user,
	refresh_tokens,
	reset_password,
	serialize_user
)
from flask_jwt_extended import set_access_cookies, set_refresh_cookies
from models.models import User
from services.admin_services import get_public_statistics
from limiter import limiter
from flask import g
from utils.request_context import current_user_id
from utils.telemetry import LOGIN_ATTEMPTS

auth_bp = Blueprint('auth', __name__)
logger = logging.getLogger(__name__)


@auth_bp.get('/public/statistics')
def public_statistics():
	return jsonify(get_public_statistics())


def validated_payload(required_fields):
	payload = request.get_json(silent=True)
	if not isinstance(payload, dict):
		return None, 'A JSON object is required'
	cleaned = {field: str(payload.get(field, '')).strip() for field in required_fields}
	missing = [field for field, value in cleaned.items() if not value]
	if missing:
		return None, f"Missing fields: {', '.join(missing)}"
	return cleaned, None


@auth_bp.post('/register')
@limiter.limit('5 per hour')
def register():
	data, error = validated_payload(['username', 'fullname', 'email', 'password', 'contact_no', 'role'])
	if error:
		return jsonify(error=error), 400
	try:
		data['role'] = data['role'].lower()
		result = register_user(data)
		status_code = result.get('status_code', 500)
		if status_code >= 400:
			return jsonify(result), status_code
		user = User.query.filter_by(id=result.get('user_id')).first()
		if not user:
			return jsonify(error='Registration completed but user could not be loaded'), 500
		return jsonify(message=result.get('message'), user=serialize_user(user)), 201
	except ValueError:
		return jsonify(error='Invalid registration data'), 400


@auth_bp.post('/login')
@limiter.limit('10 per minute')
def login():
	data, error = validated_payload(['email', 'password'])
	if error:
		return jsonify(error=error), 400
	try:
		user, access_token, refresh_token = login_user(data)
	except ValueError:
		LOGIN_ATTEMPTS.labels('failure').inc()
		logger.warning('login failed')
		return jsonify(error='Invalid email or password'), 401
	g.user_id = str(user.id)
	current_user_id.set(str(user.id))
	LOGIN_ATTEMPTS.labels('success').inc()
	logger.info('login succeeded', extra={'user_id': str(user.id)})

	response = make_response(jsonify(
		user=serialize_user(user)
	))
	
	set_access_cookies(response, access_token)
	set_refresh_cookies(response, refresh_token)
	return response


@auth_bp.post('/forget-password')
@limiter.limit('5 per hour')
def request_password_reset():
	data, error = validated_payload(['email'])
	if error:
		return jsonify(error=error), 400
	try:
		return jsonify(forget_password(data)), 202
	except ValueError as exc:
		# Do not reveal whether an account exists.
		return jsonify(message='If the account exists, a password reset OTP has been sent'), 202
	except RuntimeError:
		return jsonify(error='password_reset_unavailable', message='Password reset is temporarily unavailable.'), 503


@auth_bp.post('/reset-password')
@limiter.limit('10 per hour')
def complete_password_reset():
	data, error = validated_payload(['otp', 'new_password', 'confirm_password'])
	if error:
		return jsonify(error=error), 400
	try:
		return jsonify(reset_password(data)), 200
	except ValueError as exc:
		return jsonify(error=str(exc)), 400
	except RuntimeError:
		return jsonify(error='password_reset_unavailable', message='Password reset is temporarily unavailable.'), 503


@auth_bp.post('/refresh')
@jwt_required(refresh=True)
@limiter.limit('30 per minute')
def refresh():
	claims = get_jwt()
	consumed = consume_refresh_token(claims)
	if consumed is None:
		return jsonify(
			error='dependency_unavailable',
			message='Token service is temporarily unavailable.',
		), 503
	if not consumed:
		return jsonify(error='Refresh token reuse detected'), 401
	if not revoke_token(claims):
		return jsonify(
			error='dependency_unavailable',
			message='Token service is temporarily unavailable.',
		), 503
	access_token, refresh_token_value = refresh_tokens(get_jwt_identity())

	response = make_response(
		jsonify(
			message='Token refreshed'
		)
	)
	set_access_cookies(response, access_token)
	set_refresh_cookies(response, refresh_token_value)
	return response


@auth_bp.get('/me')
@jwt_required()
def me():
	from models.models import User
	user = User.query.get(int(get_jwt_identity()))
	if not user or user.is_deleted or user.is_blacklist:
		return jsonify(error='Account unavailable'), 401
	return jsonify(user=serialize_user(user))


@auth_bp.post('/logout')
@jwt_required(optional=True)
def logout():
	claims = get_jwt()
	if claims and not revoke_token(claims):
		return jsonify(
			error='dependency_unavailable',
			message='Token service is temporarily unavailable; retry logout.',
		), 503

	refresh_cookie = request.cookies.get(current_app.config['JWT_REFRESH_COOKIE_NAME'])
	if refresh_cookie:
		try:
			refresh_claims = decode_token(refresh_cookie)
		except JWTExtendedException:
			logger.info('Ignoring invalid refresh cookie during logout')
		else:
			if not revoke_token(refresh_claims):
				return jsonify(
					error='dependency_unavailable',
					message='Token service is temporarily unavailable; retry logout.',
				), 503

	response = make_response(jsonify(message='Logged out'))
	unset_jwt_cookies(response)
	return response




                          