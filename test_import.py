import sys
sys.path.insert(0, 'backend')

import os
os.environ['DATABASE_URL'] = 'sqlite:///./test_classification.db'

# Try to import the app package
try:
    import app
    print('app package imported')
    print('app.__path__:', app.__path__)
except Exception as e:
    print(f'Error importing app: {e}')

# Try to import main
try:
    from app.main import app as a
    print('app.main imported successfully')
except Exception as e:
    print(f'Error importing app.main: {e}')