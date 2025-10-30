from flask import Blueprint, request, jsonify
from .models import db, User
from flask_bcrypt import Bcrypt
from flask_jwt_extended import create_access_token
from datetime import date
import re
import secrets
import string

auth_blueprint = Blueprint('auth', __name__)
bcrypt = Bcrypt()

# Country codes to validate phone numbers
VALID_COUNTRY_CODES = ['+228', '+229', '+226', '+225', '+223', '+237'] # TG, BJ, BF, CI, ML, CM

def validate_phone_number(phone_number):
    """
    Validates that the phone number starts with a supported country code.
    """
    return any(phone_number.startswith(code) for code in VALID_COUNTRY_CODES)

def validate_password(password):
    """
    Validates password complexity: 8 chars, 1 uppercase, 1 digit.
    """
    return (
        len(password) >= 8 and
        re.search(r"[A-Z]", password) and
        re.search(r"[0-9]", password)
    )

def generate_referral_code(length=8):
    """
    Generates a unique random string for the referral code.
    """
    while True:
        code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(length))
        if not User.query.filter_by(referral_code=code).first():
            return code

@auth_blueprint.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    phone_number = data.get('phone_number')
    password = data.get('password')
    referral_code = data.get('referral_code') # Optional

    # Basic validation
    if not phone_number or not password:
        return jsonify({"msg": "Phone number and password are required"}), 400

    # Business logic validation
    if not validate_phone_number(phone_number):
        return jsonify({"msg": "Invalid country code. Supported: +228, +229, +226, +225, +223, +237"}), 400

    if User.query.filter_by(phone_number=phone_number).first():
        return jsonify({"msg": "This phone number is already registered"}), 409

    # Handle referral
    referred_by_id = None
    if referral_code:
        referrer = User.query.filter_by(referral_code=referral_code).first()
        if referrer:
            referred_by_id = referrer.id

    # Create user
    hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
    new_user = User(
        phone_number=phone_number,
        password=hashed_password,
        main_balance=500,  # Sign-up bonus
        bonus_balance=500,
        referral_code=generate_referral_code(),
        referred_by_id=referred_by_id
    )
    db.session.add(new_user)
    db.session.commit()

    # Créer un token d'accès pour le nouvel utilisateur
    access_token = create_access_token(identity=str(new_user.id))
    return jsonify(access_token=access_token), 201

@auth_blueprint.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    phone_number = data.get('phone_number')
    password = data.get('password')

    if not phone_number or not password:
        return jsonify({"msg": "Phone number and password are required"}), 400

    user = User.query.filter_by(phone_number=phone_number).first()

    if user and bcrypt.check_password_hash(user.password, password):
        # The daily bonus is now handled by a separate cron job.
        access_token = create_access_token(identity=str(user.id))
        return jsonify(access_token=access_token)

    return jsonify({"msg": "Invalid phone number or password"}), 401