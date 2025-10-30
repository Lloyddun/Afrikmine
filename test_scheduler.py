import os
import sys
sys.path.append('.')

# Set environment variables for testing
os.environ['FLASK_DEBUG'] = 'True'
os.environ['SECRET_KEY'] = 'dev-secret-key'
os.environ['JWT_SECRET_KEY'] = 'jwt-dev-secret-key'
os.environ['CRON_SECRET'] = 'dev-cron-secret'

from api.index import create_app

print('Creating app and testing scheduler initialization...')
try:
    app = create_app()
    print('App created successfully!')
    print('Scheduler should be initialized and jobs registered.')
except Exception as e:
    print(f'Error creating app: {e}')
    import traceback
    traceback.print_exc()
