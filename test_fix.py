#!/usr/bin/env python3
"""
Simple test script to verify the fix for the AttributeError in plans.py
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from api.index import create_app

def test_plans_endpoint():
    """Test that the plans endpoint handles non-existent users properly"""
    app = create_app()

    with app.app_context():
        from api.models import db, User, Plan
        from flask_jwt_extended import create_access_token

        # Create test database
        db.create_all()

        # Create a test plan
        plan = Plan(name="Test Plan", amount=1000, daily_gain=100, duration_days=30)
        db.session.add(plan)
        db.session.commit()

        # Test with a non-existent user ID
        fake_user_id = 999
        access_token = create_access_token(identity=str(fake_user_id))

        with app.test_client() as client:
            headers = {'Authorization': f'Bearer {access_token}'}
            response = client.post('/api/plans/invest',
                                 json={'plan_id': plan.id},
                                 headers=headers)

            print(f"Response status: {response.status_code}")
            print(f"Response data: {response.get_json()}")

            # Should return 404 User not found
            assert response.status_code == 404
            assert response.get_json()['msg'] == 'User not found'

        print("✅ Test passed: Non-existent user properly handled")

if __name__ == "__main__":
    test_plans_endpoint()
