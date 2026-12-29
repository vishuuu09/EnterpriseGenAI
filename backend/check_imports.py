import sys
import os

# Add backend to path
backend_path = r'C:\Users\91918\EnterpriseGenAI\backend'
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

print("Python executable:", sys.executable)
print("Python path:", sys.path[:3])
print()

# Test 1: Basic import
try:
    from app.core.database import engine
    print("✓ engine import OK")
    print(f"  Engine type: {type(engine)}")
except Exception as e:
    print(f"✗ engine import failed: {type(e).__name__}: {e}")

# Test 2: Config import
try:
    from app.core.config import Settings, settings
    print("✓ Settings import OK")
    print(f"  debug={settings.debug}")
    print(f"  database_url={settings.database_url}")
except Exception as e:
    print(f"✗ Settings import failed: {type(e).__name__}: {e}")

# Test 3: Password hashing
try:
    from passlib.context import CryptContext
    pwd_context = CryptContext(schemes=['bcrypt'], deprecated='auto')
    hashed = pwd_context.hash('testpassword123')
    ok = pwd_context.verify('testpassword123', hashed)
    ok2 = not pwd_context.verify('wrongpassword', hashed)
    print(f"✓ Password hashing OK: verify_correct={ok}, verify_wrong={ok2}")
except Exception as e:
    print(f"✗ Password hashing failed: {type(e).__name__}: {e}")

# Test 4: TestClient
try:
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)
    print("✓ TestClient with app OK")

    # Test login endpoint
    response = client.post('/api/v1/auth/login', data={'username': '', 'password': ''})
    print(f"  Login empty creds: status={response.status_code}")

    # Test approval endpoint
    response = client.post('/api/v1/approvals/approve', json={'approval_id': 1, 'reviewer_id': 999})
    print(f"  Approve unauthorized: status={response.status_code}")
except Exception as e:
    print(f"✗ TestClient failed: {type(e).__name__}: {e}")

print()
print("All basic checks complete.")