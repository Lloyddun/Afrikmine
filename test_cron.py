#!/usr/bin/env python3
import os
import sys
sys.path.append('.')

# Set environment variables for testing
os.environ['FLASK_DEBUG'] = 'True'
os.environ['SECRET_KEY'] = 'dev-secret-key'
os.environ['JWT_SECRET_KEY'] = 'jwt-dev-secret-key'
os.environ['CRON_SECRET'] = 'dev-cron-secret'

from api.index import create_app

def test_cron_functions():
    """Test the cron functions directly"""
    print('Testing cron functions...')

    try:
        app = create_app()

        with app.app_context():
            from api.models import db, Plan, User, Investment
            from api.cron import _process_daily_gains_internal

            print('App context created successfully')

            # Check if plans exist
            plans = Plan.query.all()
            print(f'Found {len(plans)} plans in database')

            # Check if there are active investments
            investments = Investment.query.filter_by(status='active').all()
            print(f'Found {len(investments)} active investments')

            if investments:
                print('Testing gain processing...')
                processed_count = _process_daily_gains_internal()
                print(f'Processed gains for {processed_count} investments')
            else:
                print('No active investments to process')

        print('Test completed successfully!')

    except Exception as e:
        print(f'Error during test: {e}')
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    test_cron_functions()
