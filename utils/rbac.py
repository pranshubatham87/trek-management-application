from functools import wraps

from flask import jsonify
from flask_jwt_extended import get_jwt_identity, jwt_required

from models.models import User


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

            user = User.query.get(user_id)
            if not user or user.is_deleted or user.is_blacklist or not user.is_active:
                return jsonify(error='User not found'), 401

            if user.role.lower() not in roles:
                return jsonify(error='Insufficient permissions'), 403

            return view(*args, **kwargs)

        return wrapped

    return decorator


admin_required = role_required('admin')
