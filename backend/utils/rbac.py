from functools import wraps

from flask import g, jsonify
from flask_jwt_extended import get_jwt_identity, jwt_required

from models.models import User
from config.database import db
from utils.request_context import current_user_id


def role_required(*allowed_roles):
    roles = {role.lower() for role in allowed_roles}

    def decorator(view):
        @wraps(view)
        @jwt_required()
        def wrapped(*args, **kwargs):
            try:
                user_id = int(get_jwt_identity())
            except (TypeError, ValueError):
                return jsonify(error='Invalid user identity'), 401

            user = db.session.get(User, user_id)
            if not user or user.is_deleted or user.is_blacklist or not user.is_active:
                return jsonify(error='User not found'), 401
            current_user_id.set(str(user.id))
            g.user_id = str(user.id)

            if user.role.lower() not in roles:
                return jsonify(error='Insufficient permissions'), 403

            return view(*args, **kwargs)

        return wrapped

    return decorator


admin_required = role_required('admin')
