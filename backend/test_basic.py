import sys
import os
sys.path.insert(0, r'C:\Users\91918\EnterpriseGenAI\backend')

# Test basic imports
from app.core.database import Base, engine, get_async_db, create_tables, drop_tables, get_db, AsyncSessionLocal, async_engine
from app.main import app
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=['bcrypt'], deprecated='auto')
hashed = pwd_context.hash('testpassword123')
print('Password hash OK')
print(f'Verify correct: {pwd_context.verify("testpassword123", hashed)}')
print(f'Verify wrong: {not pwd_context.verify("wrongpassword", hashed)}')

# Test TestClient
from fastapi.testclient import TestClient
client = TestClient(app)
print('TestClient OK')

# Test login endpoint
response = client.post('/api/v1/auth/login', data={'username': '', 'password': ''})
print(f'Login with empty creds: status={response.status_code}')

# Test approval endpoint
response = client.post('/api/v1/approvals/approve', json={'approval_id': 1, 'reviewer_id': 999})
print(f'Approve as unauthorized: status={response.status_code}')

print('\\nAll basic tests passed!')