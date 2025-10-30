import click
from flask.cli import with_appcontext
from .models import db, User, Plan
from flask_bcrypt import Bcrypt
import os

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


@click.command('init-db')
@with_appcontext
def init_db_command():
    """Clear the existing data and create new tables."""
    db.create_all()
    bcrypt = Bcrypt()
    _create_initial_admin(bcrypt)
    _seed_initial_plans()
    click.echo('Initialized the database.')

def init_app(app):
    app.cli.add_command(init_db_command)
