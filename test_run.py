#!/usr/bin/env python3
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.getcwd(), 'backend'))

# Patch DATABASE_URL
os.environ['DATABASE_URL'] = 'sqlite:///./test_classification.db'

# Import the app package
import app
print('app package imported successfully')
print('app.__file__:', app.__file__)
print('app.__path__:', app.__path__)

# Check if main exists within app
import importlib
try:
    main_mod = importlib.import_module('app.main')
    print('app.main imported successfully')
    print('Type:', type(main_mod))
    print('Has app attribute:', hasattr(main_mod, 'app'))
except Exception as e:
    print(f'Error importing app.main: {type(e).__name__}: {e}')
    import traceback
    traceback.print_exc()