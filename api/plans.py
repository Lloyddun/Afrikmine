from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from .models import db, Plan, User, Investment, InvestmentStatus
from .decorators import admin_required
from datetime import datetime, timedelta

plans_blueprint = Blueprint('plans', __name__, url_prefix='/api/plans')

# --- User Routes ---

@plans_blueprint.route('/', methods=['GET'])
@jwt_required()
def list_plans():
    plans = Plan.query.all()
    return jsonify([{
        "id": plan.id, "name": plan.name, "amount": plan.amount,
        "daily_gain": plan.daily_gain, "duration_days": plan.duration_days,
        "total_return": plan.daily_gain * plan.duration_days
    } for plan in plans])

# --- Referral Commission Logic ---

def apply_referral_commissions(user, investment_amount):
    """
    Applies commissions to referrers up to 3 levels.
    """
    COMMISSION_LEVELS = {1: 0.25, 2: 0.02, 3: 0.01}

    current_referrer = user.referrer
    level = 1

    while current_referrer and level <= 3:
        commission_rate = COMMISSION_LEVELS.get(level)
        if commission_rate:
            commission_amount = investment_amount * commission_rate

            # --- MODIFICATION ---
            # Ajoute la commission au solde principal pour la rendre utilisable
            current_referrer.main_balance += commission_amount
            # Met également à jour le solde bonus pour le suivi
            current_referrer.bonus_balance += commission_amount
            current_referrer.total_referral_bonus += commission_amount
            # --- FIN DE LA MODIFICATION ---

            # Move to the next level referrer
            current_referrer = current_referrer.referrer
            level += 1
        else:
            break

@plans_blueprint.route('/invest', methods=['POST'])
@jwt_required()
def invest():
    data = request.get_json()
    plan_id = data.get('plan_id')

    if not plan_id:
        return jsonify({"msg": "Plan ID is required"}), 400

    plan = Plan.query.get(plan_id)
    if not plan:
        return jsonify({"msg": "Plan not found"}), 404

    current_user_id = get_jwt_identity()
    user = User.query.get(current_user_id)

    if not user:
        return jsonify({"msg": "User not found"}), 404

    if user.main_balance < plan.amount:
        return jsonify({"msg": "Insufficient balance"}), 400

    # Deduct from balance and create investment record
    user.main_balance -= plan.amount
    user.active_investments += plan.amount

    start_date = datetime.now()
    end_date = start_date + timedelta(days=plan.duration_days)

    new_investment = Investment(
        user_id=user.id,
        plan_id=plan.id,
        start_date=start_date,
        end_date=end_date,
        status=InvestmentStatus.ACTIVE
    )

    # Apply referral commissions if the user was referred
    if user.referred_by_id:
        apply_referral_commissions(user, plan.amount)

    db.session.add(new_investment)
    db.session.commit()

    return jsonify({"msg": f"Successfully invested in {plan.name}"}), 201
