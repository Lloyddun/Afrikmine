import os
from functools import wraps
from flask import jsonify
from flask_jwt_extended import get_jwt_identity

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        current_user_id = get_jwt_identity()
        admin_id = int(os.environ.get('ADMIN_USER_ID', 1))
        if int(current_user_id) != admin_id:
            return jsonify({"msg": "Admins only!"}), 403
        return fn(*args, **kwargs)
    return wrapper