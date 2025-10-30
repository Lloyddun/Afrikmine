import unittest
from unittest.mock import patch, MagicMock
from app import create_app
from api.models import db, User, Transaction, TransactionStatus

from api.tasks import reinit_scheduler

class MoneyFusionIntegrationTest(unittest.TestCase):
    def setUp(self):
        reinit_scheduler()
        self.app = create_app(
            cli_mode=False,
            TESTING=True,
            SQLALCHEMY_DATABASE_URI='sqlite:///:memory:',
            SCHEDULER_API_ENABLED=False,
            MONEY_FUSION_API_KEY='test_api_key',
            MONEY_FUSION_PRIVATE_KEY='test_private_key'
        )
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()
            self.setup_test_user()

    def tearDown(self):
        with self.app.app_context():
            from api.tasks import scheduler
            if scheduler.running:
                scheduler.shutdown()
            db.session.remove()
            db.drop_all()

    def setup_test_user(self):
        user = User(phone_number='+22899999999', password='password')
        db.session.add(user)
        db.session.commit()
        self.user_id = user.id

    @patch('requests.post')
    def test_deposit_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "statut": True,
            "token": "test_token",
            "url": "http://test.com"
        }
        mock_post.return_value = mock_response

        with self.app.app_context():
            from flask_jwt_extended import create_access_token
            access_token = create_access_token(identity=str(self.user_id))

        response = self.client.post(
            '/api/payments/deposit',
            json={'amount': 3000},
            headers={'Authorization': f'Bearer {access_token}'}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['type'], 'automatic')

    @patch('requests.post')
    def test_withdrawal_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "statut": True,
            "tokenPay": "test_withdrawal_token"
        }
        mock_post.return_value = mock_response

        with self.app.app_context():
            user = User.query.get(self.user_id)
            user.main_balance = 10000
            db.session.commit()
            from flask_jwt_extended import create_access_token
            access_token = create_access_token(identity=str(self.user_id))

        response = self.client.post(
            '/api/withdrawals/withdraw',
            json={
                'amount': 6000,
                'phone_number': '+22899999999',
                'country_code': 'ci',
                'withdraw_mode': 'mtn-ci'
            },
            headers={'Authorization': f'Bearer {access_token}'}
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json['msg'], 'Votre demande de retrait a été soumise avec succès.')

if __name__ == '__main__':
    unittest.main()
