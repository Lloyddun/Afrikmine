from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from .models import db, User, Transaction, Investment, Plan
from datetime import date

user_blueprint = Blueprint('user', __name__)

@user_blueprint.route('/dashboard', methods=['GET'])
@jwt_required()
def dashboard():
    """
    Provides a summary of the user's account.
    """
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)

    if not user:
        return jsonify({"msg": "User not found"}), 404

    # In a real app, these values would be calculated, but for now, we read them.
    # The daily gain calculation will update these fields.
    dashboard_data = {
        "main_balance": user.main_balance,
        "total_gains": user.total_gains,
        "daily_gains": user.daily_gains, # This might be reset daily
        "bonus_balance": user.bonus_balance,
        "active_investments_amount": user.active_investments,
        # --- NOUVEAU : Ajout des informations de parrainage ---
        "referral_code": user.referral_code,
        "referral_link": f"{request.host_url}register/{user.referral_code}"
    }

    return jsonify(dashboard_data), 200

@user_blueprint.route('/transactions/history', methods=['GET'])
@jwt_required()
def transaction_history():
    """
    Retrieves the transaction history for the authenticated user.
    """
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)

    if not user:
        return jsonify({"msg": "User not found"}), 404

    transactions = Transaction.query.filter_by(user_id=user.id).order_by(Transaction.created_at.desc()).all()

    return jsonify([{
        'id': t.id,
        'type': t.transaction_type.name,
        'amount': t.amount,
        'status': t.status.name,
        'created_at': t.created_at.isoformat()
    } for t in transactions])


def mask_phone_number(phone):
    """Masks a phone number, e.g., +22890123456 -> +228****3456"""
    if len(phone) > 8:
        return f"{phone[:4]}****{phone[-4:]}"
    return phone

@user_blueprint.route('/referrals/list', methods=['GET'])
@jwt_required()
def referral_list():
    """
    Retrieves the list of level 1 referrals for the authenticated user.
    """
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)

    if not user:
        return jsonify({"msg": "User not found"}), 404
        
    level1_referrals = user.referrals.order_by(User.created_at.desc()).all()

    return jsonify([{
        'id': ref.id,
        'phone_number': mask_phone_number(ref.phone_number),
        'join_date': ref.created_at.isoformat()
    } for ref in level1_referrals])


@user_blueprint.route('/referrals', methods=['GET'])
@jwt_required()
def referral_details():
    """
    Provides details about the user's referrals and commissions.
    This endpoint is optimized to reduce database queries.
    """
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)

    if not user:
        return jsonify({"msg": "User not found"}), 404

    # --- Optimized Referral Counting ---

    # Get Level 1 referrals
    level1_referrals = user.referrals.all()
    level1_count = len(level1_referrals)

    level2_count = 0
    level3_count = 0

    if level1_referrals:
        level1_ids = [ref.id for ref in level1_referrals]

        # Get Level 2 referrals
        level2_referrals = User.query.filter(User.referred_by_id.in_(level1_ids)).all()
        level2_count = len(level2_referrals)

        if level2_referrals:
            level2_ids = [ref.id for ref in level2_referrals]
            # Get Level 3 referrals count
            level3_count = User.query.filter(User.referred_by_id.in_(level2_ids)).count()

    referral_data = {
        "referral_code": user.referral_code,
        "referral_link": f"{request.host_url}register/{user.referral_code}",
        "total_referral_bonus": user.total_referral_bonus,
        "level_1_referrals": level1_count,
        "level_2_referrals": level2_count,
        "level_3_referrals": level3_count,
    }

    return jsonify(referral_data), 200

@user_blueprint.route('/claim-bonus', methods=['POST'])
@jwt_required()
def claim_daily_bonus():
    """
    Allows a user to claim their daily bonus of 30 FCFA.
    """
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)

    if not user:
        return jsonify({"msg": "User not found"}), 404

    today = date.today()

    # Check if the bonus for today has already been claimed
    if user.last_bonus_claim_date and user.last_bonus_claim_date >= today:
        return jsonify({"msg": "Vous avez déjà réclamé votre bonus aujourd'hui."}), 400

    # Grant the bonus
    bonus_amount = 50
    user.main_balance += bonus_amount
    user.bonus_balance += bonus_amount
    user.last_bonus_claim_date = today

    db.session.commit()

    return jsonify({
        "msg": "Bonus de 50 FCFA réclamé avec succès.",
        "main_balance": user.main_balance,
        "bonus_balance": user.bonus_balance
    }), 200
    
# Ajoutez ce code à la fin du fichier api/user.py

@user_blueprint.route('/referrals/full-list', methods=['GET'])
@jwt_required()
def full_referral_list():
    """
    Retrieves a complete list of referrals on all 3 levels,
    plus summary statistics.
    """
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user:
        return jsonify({"msg": "User not found"}), 404

    # --- Referral Calculation ---
    # This logic is consolidated to avoid multiple queries and ensure consistency.

    # Level 1
    level1_referrals = user.referrals.order_by(User.created_at.desc()).all()
    level1_data = [{
        'phone_number': mask_phone_number(ref.phone_number),
        'join_date': ref.created_at.isoformat()
    } for ref in level1_referrals]

    # Level 2
    level2_data = []
    level2_referrals = []
    level1_ids = [ref.id for ref in level1_referrals]
    if level1_ids:
        level2_referrals = User.query.filter(User.referred_by_id.in_(level1_ids)).order_by(User.created_at.desc()).all()
        level2_data = [{
            'phone_number': mask_phone_number(ref.phone_number),
            'join_date': ref.created_at.isoformat()
        } for ref in level2_referrals]

    # Level 3
    level3_data = []
    level3_referrals = []
    level2_ids = [ref.id for ref in level2_referrals]
    if level2_ids:
        level3_referrals = User.query.filter(User.referred_by_id.in_(level2_ids)).order_by(User.created_at.desc()).all()
        level3_data = [{
            'phone_number': mask_phone_number(ref.phone_number),
            'join_date': ref.created_at.isoformat()
        } for ref in level3_referrals]

    # --- Response Payload ---
    return jsonify({
        # Summary Stats for the new display
        "total_referral_bonus": user.total_referral_bonus,
        "level_1_referrals": len(level1_referrals),
        "level_2_referrals": len(level2_referrals),
        "level_3_referrals": len(level3_referrals),

        # Detailed Lists for the existing history tabs
        'level1': level1_data,
        'level2': level2_data,
        'level3': level3_data
    })