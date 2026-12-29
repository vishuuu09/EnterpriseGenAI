import os

os.environ['DATABASE_URL'] = 'sqlite:///./test_classification.db'

import app.core.database as db_mod

db_mod.engine = __import__('sqlalchemy').create_engine('sqlite:///./test_classification.db', echo=False)

from sqlalchemy import inspect
from sqlalchemy.orm import Session as SessionClass

# Ensure tables exist
inspector = inspect(db_mod.engine)
if not inspector.has_table('users'):
    from app.core.database import Base
    Base.metadata.create_all(bind=db_mod.engine)

connection = db_mod.engine.connect()
transaction = connection.begin()
session = SessionClass(bind=connection)

# Ensure role exists
from app.models import Role

role = session.query(Role).filter(Role.name == 'user').first()
if not role:
    role = Role(name='user', description='Standard user role')
    session.add(role)
    session.commit()

from app.models import User
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=['bcrypt'], deprecated='auto')

# Create user
hashed_password = pwd_context.hash('testpassword123')
user = User(
    email='test@example.com',
    hashed_password=hashed_password,
    full_name='Test User',
)
user.roles.append(role)
session.add(user)
session.commit()
session.refresh(user)
print('Created user:', user.id, user.email)
print('Password verify works:', pwd_context.verify('testpassword123', user.hashed_password))

# Test login manually
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)

login_data = {
    'username': user.email,
    'password': 'testpassword123',
}
response = client.post('/api/v1/auth/login', data=login_data)
print('Login status:', response.status_code)
if response.status_code == 200:
    print('Login OK - token received')
else:
    print('Login failed - detail:', response.json().get('detail', 'N/A') if response.json() else 'N/A')
