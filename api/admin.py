# api/admin.py

from flask import Blueprint, jsonify, request
from sqlalchemy import func
from datetime import datetime, timedelta
from flask_jwt_extended import jwt_required
from .models import db, WithdrawalRequest, Transaction, TransactionStatus, TransactionType, User, Plan
from .decorators import admin_required
from .lygos_client import send_money
import requests

admin_bp = Blueprint('admin_bp', __name__, url_prefix='/api/v1/admin')

@admin_bp.route('/stats', methods=['GET'])
@jwt_required()
@admin_required
def get_admin_stats():
    """
    Retrieves key statistics for the admin dashboard.
    """
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=now.weekday())
    month_start = today_start.replace(day=1)

    total_users = User.query.count()
    new_users_today = User.query.filter(User.created_at >= today_start).count()
    new_users_this_week = User.query.filter(User.created_at >= week_start).count()
    new_users_this_month = User.query.filter(User.created_at >= month_start).count()

    total_deposits = db.session.query(func.sum(Transaction.amount)).filter(
        Transaction.transaction_type == TransactionType.DEPOSIT,
        Transaction.status == TransactionStatus.COMPLETED
    ).scalar() or 0.0

    total_withdrawals = db.session.query(func.sum(WithdrawalRequest.amount)).filter(
        WithdrawalRequest.status.in_([TransactionStatus.COMPLETED, TransactionStatus.PENDING])
    ).scalar() or 0.0

    total_user_balance = db.session.query(func.sum(User.main_balance)).scalar() or 0.0

    pending_withdrawals_count = db.session.query(func.count(WithdrawalRequest.id)).filter(
        WithdrawalRequest.status == TransactionStatus.PENDING
    ).scalar() or 0

    pending_withdrawals_total = db.session.query(func.sum(WithdrawalRequest.amount)).filter(
        WithdrawalRequest.status == TransactionStatus.PENDING
    ).scalar() or 0.0

    return jsonify({
        'total_users': total_users,
        'new_users_today': new_users_today,
        'new_users_this_week': new_users_this_week,
        'new_users_this_month': new_users_this_month,
        'total_deposits': total_deposits,
        'total_withdrawals': total_withdrawals,
        'total_user_balance': total_user_balance,
        'pending_withdrawals_count': pending_withdrawals_count,
        'pending_withdrawals_total': pending_withdrawals_total
    })

# --- Withdrawal Management ---

@admin_bp.route('/withdrawals', methods=['GET'])
@jwt_required()
@admin_required
def get_withdrawal_requests():
    """
    Retrieves all withdrawal requests, with optional status filtering.
    """
    status_filter = request.args.get('status')
    query = WithdrawalRequest.query

    if status_filter:
        try:
            status_enum = TransactionStatus[status_filter.upper()]
            query = query.filter(WithdrawalRequest.status == status_enum)
        except KeyError:
            return jsonify({'message': 'Invalid status value'}), 400

    withdrawals = query.order_by(WithdrawalRequest.created_at.desc()).all()

    return jsonify([{
        'id': w.id,
        'user_id': w.user_id,
        'amount': w.amount,
        'phone_number': f"+{w.country_code}{w.phone_number}",
        'status': w.status.name,
        'created_at': w.created_at.isoformat(),
        'user': {
            'id': w.user.id,
            'phone_number': w.user.phone_number
        }
    } for w in withdrawals])

@admin_bp.route('/withdrawals/<int:request_id>/approve', methods=['POST'])
@jwt_required()
@admin_required
def approve_withdrawal_request(request_id):
    """
    Approves a withdrawal request and initiates the transfer.
    """
    withdrawal_request = WithdrawalRequest.query.get_or_404(request_id)

    if withdrawal_request.status != TransactionStatus.PENDING:
        return jsonify({'message': 'Request has already been processed.'}), 400

    try:
        response = send_money(
            phone_number=withdrawal_request.phone_number,
            amount=withdrawal_request.amount,
            country_code=withdrawal_request.country_code,
            mode=withdrawal_request.withdraw_mode
        )

        # Since Lygos withdrawals are manual, we'll mark as completed immediately
        # In a real implementation, this would be processed manually by admins
        withdrawal_request.status = TransactionStatus.COMPLETED
        if withdrawal_request.transaction:
            withdrawal_request.transaction.status = TransactionStatus.COMPLETED
        db.session.commit()

        # Send notification about manual processing needed
        from .encryption_manager import encryption_manager
        encryption_manager.send_telegram_notification(
            f"💰 Retrait Approuvé (Traitement Manuel Requis)\n"
            f"• ID: {withdrawal_request.id}\n"
            f"• Utilisateur: {withdrawal_request.user_id}\n"
            f"• Montant: {withdrawal_request.amount} FCFA\n"
            f"• Téléphone: +{withdrawal_request.country_code}{withdrawal_request.phone_number}\n"
            f"• Mode: {withdrawal_request.withdraw_mode}"
        )

        return jsonify({'message': 'Withdrawal approved. Manual processing required.'})

    except Exception as e:
        return jsonify({'message': str(e)}), 500

@admin_bp.route('/withdrawals/<int:request_id>/reject', methods=['POST'])
@jwt_required()
@admin_required
def reject_withdrawal_request(request_id):
    """
    Rejects a withdrawal request and refunds the user.
    """
    data = request.get_json()
    if not data or 'reason' not in data:
        return jsonify({'message': 'Rejection reason is required.'}), 400

    withdrawal_request = WithdrawalRequest.query.get_or_404(request_id)

    if withdrawal_request.status != TransactionStatus.PENDING:
        return jsonify({'message': 'Request has already been processed.'}), 400

    user = User.query.get(withdrawal_request.user_id)
    if not user:
        return jsonify({'message': 'User not found.'}), 404

    fee = withdrawal_request.amount * 0.15
    total_to_refund = withdrawal_request.amount + fee
    user.main_balance += total_to_refund

    withdrawal_request.status = TransactionStatus.REJECTED
    withdrawal_request.rejection_reason = data['reason']
    if withdrawal_request.transaction:
        withdrawal_request.transaction.status = TransactionStatus.REJECTED

    db.session.commit()
    return jsonify({'message': 'Withdrawal request rejected and user refunded.'})

# --- Deposit Management (for Manual Payments) ---

@admin_bp.route('/deposits', methods=['GET'])
@jwt_required()
@admin_required
def get_deposit_history():
    """
    Retrieves a list of all deposit transactions.
    """
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)

    query = Transaction.query.filter_by(transaction_type=TransactionType.DEPOSIT)
    paginated_deposits = query.order_by(Transaction.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)
    deposits = paginated_deposits.items

    return jsonify({
        'deposits': [{
            'id': d.id,
            'user_id': d.user_id,
            'amount': d.amount,
            'status': d.status.name,
            'payment_method': d.payment_method,
            'created_at': d.created_at.isoformat(),
            'user': {
                'id': d.user.id,
                'phone_number': d.user.phone_number
            }
        } for d in deposits],
        'total': paginated_deposits.total,
        'pages': paginated_deposits.pages,
        'current_page': paginated_deposits.page
    })

@admin_bp.route('/deposits/<int:transaction_id>/approve', methods=['POST'])
@jwt_required()
@admin_required
def approve_deposit(transaction_id):
    """
    Manually approves a pending deposit and credits the user's account.
    """
    transaction = Transaction.query.get_or_404(transaction_id)

    if transaction.transaction_type != TransactionType.DEPOSIT:
        return jsonify({'message': 'This is not a deposit transaction.'}), 400

    if transaction.status != TransactionStatus.PENDING:
        return jsonify({'message': 'Transaction has already been processed.'}), 400

    user = User.query.get(transaction.user_id)
    if not user:
        transaction.status = TransactionStatus.FAILED
        db.session.commit()
        return jsonify({'message': 'User not found. Transaction marked as failed.'}), 404

    user.main_balance += transaction.amount
    transaction.status = TransactionStatus.COMPLETED
    db.session.commit()
    return jsonify({'message': 'Deposit approved and user balance credited.'})

@admin_bp.route('/deposits/<int:transaction_id>/reject', methods=['POST'])
@jwt_required()
@admin_required
def reject_deposit(transaction_id):
    """
    Rejects a pending manual deposit.
    """
    transaction = Transaction.query.get_or_404(transaction_id)

    if transaction.transaction_type != TransactionType.DEPOSIT:
        return jsonify({'message': 'This is not a deposit transaction.'}), 400

    if transaction.status != TransactionStatus.PENDING:
        return jsonify({'message': 'Transaction has already been processed.'}), 400

    transaction.status = TransactionStatus.REJECTED
    db.session.commit()
    return jsonify({'message': 'Deposit has been rejected.'})

# --- User Management ---

@admin_bp.route('/users', methods=['GET'])
@jwt_required()
@admin_required
def list_users():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    phone_search = request.args.get('phone_number')

    query = User.query
    if phone_search:
        query = query.filter(User.phone_number.like(f'%{phone_search}%'))

    paginated_users = query.paginate(page=page, per_page=per_page, error_out=False)
    users = paginated_users.items

    return jsonify({
        'users': [{
            'id': u.id, 'phone_number': u.phone_number, 'main_balance': u.main_balance,
            'bonus_balance': u.bonus_balance, 'is_active': u.is_active, 'created_at': u.created_at.isoformat()
        } for u in users],
        'total': paginated_users.total, 'pages': paginated_users.pages, 'current_page': paginated_users.page
    })

# ... (Le reste des fonctions de gestion des utilisateurs et des plans reste identique) ...

@admin_bp.route('/users/<int:user_id>', methods=['GET'])
@jwt_required()
@admin_required
def get_user_details(user_id):
    user = User.query.get_or_404(user_id)
    return jsonify({
        'id': user.id, 'phone_number': user.phone_number, 'main_balance': user.main_balance,
        'bonus_balance': user.bonus_balance, 'total_gains': user.total_gains,
        'active_investments': user.active_investments, 'is_active': user.is_active,
        'created_at': user.created_at.isoformat(),
        'last_login_date': user.last_login_date.isoformat() if user.last_login_date else None,
        'referral_code': user.referral_code, 'referred_by_id': user.referred_by_id,
        'investments_count': len(user.investments), 'transactions_count': len(user.transactions),
        'referrals_count': user.referrals.count()
    })

@admin_bp.route('/users/<int:user_id>/status', methods=['PUT'])
@jwt_required()
@admin_required
def toggle_user_status(user_id):
    user = User.query.get_or_404(user_id)
    data = request.get_json()
    is_active = data.get('is_active')

    if not isinstance(is_active, bool):
        return jsonify({'message': 'is_active must be a boolean.'}), 400

    user.is_active = is_active
    db.session.commit()
    status = "activated" if user.is_active else "suspended"
    return jsonify({'message': f'User account has been {status}.'})

@admin_bp.route('/users/<int:user_id>/adjust-balance', methods=['POST'])
@jwt_required()
@admin_required
def adjust_user_balance(user_id):
    user = User.query.get_or_404(user_id)
    data = request.get_json()
    amount = data.get('amount')
    reason = data.get('reason')

    if not isinstance(amount, (int, float)) or not reason:
        return jsonify({'message': 'Amount and reason are required.'}), 400

    new_transaction = Transaction(
        user_id=user.id, transaction_type=TransactionType.BONUS, amount=amount,
        status=TransactionStatus.COMPLETED, reference_id=f"Admin adjustment: {reason}"
    )
    user.main_balance += amount
    db.session.add(new_transaction)
    db.session.commit()
    return jsonify({'message': f'User balance adjusted successfully. New balance: {user.main_balance}'})

# --- Plan Management ---

@admin_bp.route('/plans', methods=['POST'])
@jwt_required()
@admin_required
def create_plan():
    data = request.get_json()
    new_plan = Plan(
        name=data['name'], amount=data['amount'],
        daily_gain=data['daily_gain'], duration_days=data['duration_days']
    )
    db.session.add(new_plan)
    db.session.commit()
    return jsonify({"msg": "Plan created successfully"}), 201

@admin_bp.route('/plans', methods=['GET'])
@jwt_required()
@admin_required
def get_all_plans_admin():
    plans = Plan.query.all()
    return jsonify([{
        "id": plan.id, "name": plan.name, "amount": plan.amount,
        "daily_gain": plan.daily_gain, "duration_days": plan.duration_days,
        "total_return": plan.daily_gain * plan.duration_days
    } for plan in plans])

@admin_bp.route('/plans/<int:plan_id>', methods=['PUT'])
@jwt_required()
@admin_required
def update_plan(plan_id):
    plan = Plan.query.get_or_404(plan_id)
    data = request.get_json()
    plan.name = data.get('name', plan.name)
    plan.amount = data.get('amount', plan.amount)
    plan.daily_gain = data.get('daily_gain', plan.daily_gain)
    plan.duration_days = data.get('duration_days', plan.duration_days)
    db.session.commit()
    return jsonify({"msg": "Plan updated successfully"})

@admin_bp.route('/plans/<int:plan_id>', methods=['DELETE'])
@jwt_required()
@admin_required
def delete_plan(plan_id):
    plan = Plan.query.get_or_404(plan_id)
    db.session.delete(plan)
    db.session.commit()
    return jsonify({"msg": "Plan deleted successfully"})

@admin_bp.route('/system-info', methods=['GET'])
@jwt_required()
@admin_required
def get_system_info():
    server_ip = "Unknown"
    try:
        response = requests.get('https://api.ipify.org?format=json', timeout=5)
        response.raise_for_status()
        server_ip = response.json().get('ip', 'Format error')
    except requests.exceptions.RequestException as e:
        server_ip = "Could not retrieve IP"
        print(f"Error retrieving server IP: {e}")
    return jsonify({'server_ip': server_ip})