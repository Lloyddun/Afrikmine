from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.sql import func
import enum

db = SQLAlchemy()

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    phone_number = db.Column(db.String(20), unique=True, nullable=False)
    password = db.Column(db.String(128), nullable=False)
    main_balance = db.Column(db.Float, default=0.0)
    bonus_balance = db.Column(db.Float, default=0.0)
    total_referral_bonus = db.Column(db.Float, default=0.0)
    total_gains = db.Column(db.Float, default=0.0)
    daily_gains = db.Column(db.Float, default=0.0)
    active_investments = db.Column(db.Float, default=0.0)
    last_login_date = db.Column(db.Date, nullable=True)
    referral_code = db.Column(db.String(10), unique=True, nullable=True)
    referred_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    last_bonus_claim_date = db.Column(db.Date, nullable=True)

    investments = db.relationship('Investment', backref='investor', lazy=True)
    referrals = db.relationship('User',
        backref=db.backref('referrer', remote_side=[id]),
        lazy='dynamic'
    )

    def __repr__(self):
        return f'<User {self.phone_number}>'

class Plan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    daily_gain = db.Column(db.Float, nullable=False)
    duration_days = db.Column(db.Integer, nullable=False)

    def __repr__(self):
        return f'<Plan {self.name}>'

class InvestmentStatus(enum.Enum):
    ACTIVE = 'active'
    COMPLETED = 'completed'

class Investment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    plan_id = db.Column(db.Integer, db.ForeignKey('plan.id'), nullable=False)
    start_date = db.Column(db.DateTime(timezone=True), server_default=func.now())
    end_date = db.Column(db.DateTime(timezone=True), nullable=False)
    status = db.Column(db.Enum(InvestmentStatus), default=InvestmentStatus.ACTIVE, nullable=False)
    last_gain_date = db.Column(db.DateTime(timezone=True), nullable=True)

    plan = db.relationship('Plan')

    def __repr__(self):
        return f'<Investment {self.id} by User {self.user_id}>'

class TransactionType(enum.Enum):
    DEPOSIT = 'deposit'
    WITHDRAWAL = 'withdrawal'
    BONUS = 'bonus'
    INVESTMENT = 'investment'
    GAIN = 'gain'

class TransactionStatus(enum.Enum):
    PENDING = 'pending'
    COMPLETED = 'completed'
    FAILED = 'failed'
    CANCELLED = 'cancelled'
    REJECTED = 'rejected'

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    transaction_type = db.Column(db.Enum(TransactionType), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_method = db.Column(db.String(50), nullable=True)  # Nouveau champ
    status = db.Column(db.Enum(TransactionStatus), default=TransactionStatus.PENDING, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    updated_at = db.Column(db.DateTime(timezone=True), onupdate=func.now())
    reference_id = db.Column(db.String(100), nullable=True) # For external API reference

    user = db.relationship('User', backref='transactions')

    def __repr__(self):
        return f'<Transaction {self.id} - {self.transaction_type.name} by User {self.user_id}>'

class WithdrawalRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    transaction_id = db.Column(db.Integer, db.ForeignKey('transaction.id'), nullable=True)
    amount = db.Column(db.Float, nullable=False)
    phone_number = db.Column(db.String(20), nullable=False)
    country_code = db.Column(db.String(5), nullable=False)
    withdraw_mode = db.Column(db.String(50), nullable=False)
    status = db.Column(db.Enum(TransactionStatus), default=TransactionStatus.PENDING, nullable=False)
    rejection_reason = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    updated_at = db.Column(db.DateTime(timezone=True), onupdate=func.now())

    user = db.relationship('User', backref='withdrawal_requests')
    transaction = db.relationship('Transaction', backref='withdrawal_request')

    def __repr__(self):
        return f'<WithdrawalRequest {self.id} by User {self.user_id}>'

class PaymentProvider(enum.Enum):
    LYGOS = 'lygos'

class PaymentProviderRotation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    current_provider = db.Column(db.Enum(PaymentProvider), default=PaymentProvider.LYGOS, nullable=False)
    deposit_count = db.Column(db.Integer, default=0, nullable=False)
    rotation_threshold = db.Column(db.Integer, default=7, nullable=False)
    last_rotation_date = db.Column(db.DateTime(timezone=True), server_default=func.now())
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    updated_at = db.Column(db.DateTime(timezone=True), onupdate=func.now())

    def __repr__(self):
        return f'<PaymentProviderRotation - Current: {self.current_provider.name}, Count: {self.deposit_count}>'

class EncryptionKey(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key_name = db.Column(db.String(100), unique=True, nullable=False)
    encrypted_key = db.Column(db.Text, nullable=False)  # Clé chiffrée avec Telegram
    telegram_chat_id = db.Column(db.String(50), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    updated_at = db.Column(db.DateTime(timezone=True), onupdate=func.now())

    def __repr__(self):
        return f'<EncryptionKey {self.key_name}>'
