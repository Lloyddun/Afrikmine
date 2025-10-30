import os
from flask import Blueprint, request, jsonify
from .models import db, Investment, User, InvestmentStatus, Plan, WithdrawalRequest, TransactionStatus
from datetime import datetime, date, time

cron_blueprint = Blueprint('cron', __name__)

# Secret key to protect the cron endpoint
CRON_SECRET = os.environ.get('CRON_SECRET', 'dev-cron-secret')

def _process_daily_gains_internal():
    """Internal function to process daily gains - can be called directly by scheduler"""
    today = date.today()

    # Get all active investments
    active_investments = Investment.query.filter_by(status=InvestmentStatus.ACTIVE).all()

    processed_count = 0
    for investment in active_investments:
        user = investment.investor
        plan = investment.plan

        # Check if the investment period has ended
        if today >= investment.end_date.date():
            investment.status = InvestmentStatus.COMPLETED
            user.active_investments -= plan.amount
        else:
            # Check if gain for today has already been credited
            last_gain_date = investment.last_gain_date
            if last_gain_date is None or last_gain_date.date() < today:
                # Add daily gain
                user.main_balance += plan.daily_gain
                user.total_gains += plan.daily_gain
                user.daily_gains += plan.daily_gain
                investment.last_gain_date = datetime.combine(today, time(0, 0))
                processed_count += 1

    db.session.commit()
    return processed_count

@cron_blueprint.route('/process-gains', methods=['POST'])
def process_daily_gains():
    # Protection
    auth_header = request.headers.get('Authorization')
    if auth_header != f'Bearer {CRON_SECRET}':
        return jsonify({"msg": "Unauthorized"}), 401

    processed_count = _process_daily_gains_internal()

    return jsonify({"msg": f"Processed gains for {processed_count} investments."}), 200

def _process_pending_withdrawals_internal():
    """Internal function to process pending withdrawals - can be called directly by scheduler"""
    pending_withdrawals = WithdrawalRequest.query.filter_by(status=TransactionStatus.PENDING).all()

    processed_count = 0
    failed_count = 0
    for wr in pending_withdrawals:
        try:
            response = send_money(
                phone_number=wr.phone_number,
                amount=wr.amount,
                country_code=wr.country_code,
                first_name="Utilisateur",
                last_name=f"ID {wr.user_id}",
                email=f"user_{wr.user_id}@example.com",
                mode=wr.withdraw_mode
            )

            if response.get("status") == "SUCCESS":
                wr.status = TransactionStatus.COMPLETED
                if wr.transaction:
                    wr.transaction.status = TransactionStatus.COMPLETED
                processed_count += 1
            else:
                # Optionally, log the failure reason from `response`
                failed_count += 1

        except Exception as e:
            # Log the exception `e`
            failed_count += 1
            continue # Continue to the next withdrawal request

    db.session.commit()
    return processed_count, failed_count

@cron_blueprint.route('/process-withdrawals', methods=['POST'])
def process_pending_withdrawals():
    # Protection
    auth_header = request.headers.get('Authorization')
    if auth_header != f'Bearer {CRON_SECRET}':
        return jsonify({"msg": "Unauthorized"}), 401

    processed_count, failed_count = _process_pending_withdrawals_internal()

    return jsonify({
        "msg": f"Processed {processed_count} withdrawals. {failed_count} failed."
    }), 200
