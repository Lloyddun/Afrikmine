# api/frontend.py

from flask import Blueprint, render_template, redirect, url_for, request
from flask_jwt_extended import jwt_required

frontend_bp = Blueprint('frontend', __name__, template_folder='../templates', static_folder='../static')

@frontend_bp.route('/')
def index():
    return redirect(url_for('frontend.login'))

@frontend_bp.route('/register', defaults={'code': None})
@frontend_bp.route('/register/<code>')
def register(code):
    return render_template('register.html', referral_code=code or '')

@frontend_bp.route('/login')
def login():
    return render_template('login.html')

@frontend_bp.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')

@frontend_bp.route('/plans')
def plans():
    return render_template('plans.html')

@frontend_bp.route('/transactions')
def transactions():
    return render_template('transactions.html')

@frontend_bp.route('/referrals')
def referrals():
    return render_template('referrals.html')

@frontend_bp.route('/history')
def history():
    return render_template('history.html')

@frontend_bp.route('/about')
def about():
    return render_template('about.html')

@frontend_bp.route('/manual-payment')
def manual_payment():
    """Renders the manual payment instructions page."""
    amount = request.args.get('amount', '0')
    return render_template('manual_payment.html', amount=amount)

# --- Admin Routes ---
@frontend_bp.route('/admin')
def admin_index():
    return redirect(url_for('frontend.admin_dashboard'))

@frontend_bp.route('/admin/dashboard')
def admin_dashboard():
    return render_template('admin/dashboard.html')

@frontend_bp.route('/admin/users')
def admin_users():
    return render_template('admin/users.html')

@frontend_bp.route('/admin/withdrawals')
def admin_withdrawals():
    return render_template('admin/withdrawals.html')

@frontend_bp.route('/admin/plans')
def admin_plans():
    return render_template('admin/plans.html')

@frontend_bp.route('/admin/deposits')
def admin_deposits():
    return render_template('admin/deposits.html')