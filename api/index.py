# api/index.py
from datetime import timedelta #
import os
from flask import Flask
from flask_bcrypt import Bcrypt
from flask_jwt_extended import JWTManager
from flask_migrate import Migrate
from .models import db, User, Plan
import logging
from logging.handlers import RotatingFileHandler

# --- Fonctions de configuration initiale ---

def _create_initial_admin(bcrypt_instance):
    """Crée l'utilisateur admin s'il n'existe pas."""
    admin_id = int(os.environ.get('ADMIN_USER_ID', 1))

    if User.query.get(admin_id):
        print(f"Admin user with ID {admin_id} already exists. Skipping creation.")
        return

    print(f"Admin user not found. Creating a new one with ID {admin_id}...")
    admin_phone = "+22899999999"
    admin_password = "Password123"

    hashed_password = bcrypt_instance.generate_password_hash(admin_password).decode('utf-8')

    admin_user = User(
        id=admin_id,
        phone_number=admin_phone,
        password=hashed_password,
        is_active=True,
        referral_code='ADMINCODE'
    )

    try:
        db.session.add(admin_user)
        db.session.commit()
        print("Admin user created successfully.")
        print(f"  Phone: {admin_phone}")
        print(f"  Password: {admin_password}")
    except Exception as e:
        print(f"An error occurred while creating admin user: {e}")
        db.session.rollback()

def _seed_initial_plans():
    """Crée ou met à jour les plans d'investissement."""
    plans_data = [
        {'name': 'SAT 1', 'amount': 3000, 'daily_gain': 500, 'duration_days': 90},
        {'name': 'SAT 2', 'amount': 5000, 'daily_gain': 850, 'duration_days': 90},
        {'name': 'SAT 3', 'amount': 10000, 'daily_gain': 1700, 'duration_days': 90},
        {'name': 'SAT 4', 'amount': 20000, 'daily_gain': 3400, 'duration_days': 90},
        {'name': 'SAT 5', 'amount': 30000, 'daily_gain': 5000, 'duration_days': 90},
        {'name': 'SAT 6', 'amount': 50000, 'daily_gain': 8500, 'duration_days': 90},
        {'name': 'SAT 7', 'amount': 100000, 'daily_gain': 17000, 'duration_days': 90},
    ]

    print("Synchronizing investment plans...")
    for plan_info in plans_data:
        existing_plan = Plan.query.filter_by(name=plan_info['name']).first()
        if not existing_plan:
            new_plan = Plan(**plan_info)
            db.session.add(new_plan)
            print(f"  - Created plan: {plan_info['name']}")
        else:
            existing_plan.amount = plan_info['amount']
            existing_plan.daily_gain = plan_info['daily_gain']
            existing_plan.duration_days = plan_info['duration_days']

    db.session.commit()
    print("Investment plans synchronized.")

# --- Fin des fonctions de configuration ---

# App factory function
def create_app(cli_mode=True, **config_overrides):
    app = Flask(__name__, instance_relative_config=True)

    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass

    # Configuration des clés secrètes
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')
    app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET_KEY', 'jwt-dev-secret-key')

    # --- ATTENTION : Configuration de la base de données en dur ---
    # L'URL de votre base de données de production est directement dans le code.
    # Utilisation d'une base SQLite locale pour le développement

    app.config['SQLALCHEMY_DATABASE_URI'] = "sqlite:///test.db"
    app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(days=30)
    app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=30)
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    app.config.update(config_overrides)

    # Configuration des logs
    if not app.debug:
        file_handler = RotatingFileHandler('transactions.log', maxBytes=1024 * 1024, backupCount=10)
        formatter = logging.Formatter('%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]')
        file_handler.setFormatter(formatter)
        file_handler.setLevel(logging.INFO)
        app.logger.addHandler(file_handler)
        app.logger.setLevel(logging.INFO)
        app.logger.info('NEBS application started')

    # Initialisation des extensions
    db.init_app(app)
    bcrypt = Bcrypt(app)
    JWTManager(app)
    Migrate(app, db)

    # Configuration du planificateur de tâches
    from .tasks import scheduler, register_jobs
    scheduler.init_app(app)

    # Création des tables et initialisation des données
    with app.app_context():
        if not cli_mode:
            db.create_all()
            if not app.testing:
                _create_initial_admin(bcrypt)
                _seed_initial_plans()

            # Démarrer le planificateur après la création des tables
            # pour éviter les erreurs si la table des tâches n'existe pas
            if app.config.get('SCHEDULER_API_ENABLED', True):
                scheduler.start()
                register_jobs(app)

    # Enregistrement des blueprints
    from .auth import auth_blueprint
    from .user import user_blueprint
    from .plans import plans_blueprint
    from .cron import cron_blueprint
    from .payments import payments_blueprint
    from .admin import admin_bp
    from .frontend import frontend_bp
    from .withdrawals import withdrawals_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/api/auth')
    app.register_blueprint(user_blueprint, url_prefix='/api/user')
    app.register_blueprint(plans_blueprint, url_prefix='/api/plans')
    app.register_blueprint(cron_blueprint, url_prefix='/api/cron')
    app.register_blueprint(payments_blueprint, url_prefix='/api/payments')
    app.register_blueprint(withdrawals_blueprint, url_prefix='/api/withdrawals')
    app.register_blueprint(admin_bp, url_prefix='/api/v1/admin')
    app.register_blueprint(frontend_bp)

    return app
