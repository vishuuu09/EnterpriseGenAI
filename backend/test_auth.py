"""Authentication tests for EnterpriseGenAI."""
import os
import sys

# Patch DATABASE_URL to SQLite BEFORE any app imports
os.environ['DATABASE_URL'] = 'sqlite:///./test_classification.db'

sys.path.insert(0, '.')

# Import the app module
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)

from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def test_successful_login():
    """Test successful login with correct credentials."""
    # Create a test user first
    from app.core.database import Base, SessionLocal, engine
    from app.models import Role, User
    from sqlalchemy import inspect

    # Ensure tables exist
    inspector = inspect(engine)
    if not inspector.has_table('users'):
        Base.metadata.create_all(bind=engine)

    # Create admin role and user
    role = SessionLocal().query(Role).filter(Role.name == "admin").first()
    if not role:
        from app.models import Role as RoleModel
        role = RoleModel(name="admin", description="Administrator role")
        SessionLocal().add(role)
        SessionLocal().commit()

    # Check if user exists
    user = SessionLocal().query(User).filter(User.email == "admin@enterprisegenai.com").first()
    if not user:
        hashed_password = pwd_context.hash("admin123")
        user = User(
            email="admin@enterprisegenai.com",
            hashed_password=hashed_password,
            full_name="Admin User",
        )
        user.roles.append(role)
        SessionLocal().add(user)
        SessionLocal().commit()
        SessionLocal().refresh(user)

    # Now test login
    login_data = {
        "username": "admin@enterprisegenai.com",
        "password": "admin123",
    }

    response = client.post("/api/v1/auth/login", data=login_data)
    print(f"Login response status: {response.status_code}")
    print(f"Login response: {response.json()}")

    assert response.status_code == 200, f"Expected 200, got {response.status_code}"

    token_data = response.json()
    assert "access_token" in token_data
    assert token_data["token_type"] == "bearer"

    # Verify token can be decoded
    token = token_data["access_token"]
    # We need the decode_token function
    from app.security.auth import decode_token
    payload = decode_token(token)
    assert payload["sub"] == str(user.id)
    print(f"  Token payload sub: {payload['sub']}")
    print("  PASS: test_successful_login")


def test_incorrect_password():
    """Test login with incorrect password."""

    # Create a user with hashed password
    from app.core.database import Base, SessionLocal, engine
    from app.models import Role, User
    from sqlalchemy import inspect

    inspector = inspect(engine)
    if not inspector.has_table('users'):
        Base.metadata.create_all(bind=engine)

    role = SessionLocal().query(Role).filter(Role.name == "user").first()
    if not role:
        from app.models import Role as RoleModel
        role = RoleModel(name="user", description="Standard user role")
        SessionLocal().add(role)
        SessionLocal().commit()

    user = SessionLocal().query(User).filter(User.email == "test@example.com").first()
    if not user:
        user = User(
            email="test@example.com",
            hashed_password=pwd_context.hash("testpassword123"),
            full_name="Test User",
        )
        role_obj = SessionLocal().query(Role).filter(Role.name == "user").first()
        if not role_obj:
            role_obj = RoleModel(name="user", description="Standard user role")
            SessionLocal().add(role_obj)
            SessionLocal().commit()
        user.roles.append(role_obj)
        SessionLocal().add(user)
        SessionLocal().commit()
        SessionLocal().refresh(user)

    login_data = {
        "username": "test@example.com",
        "password": "wrongpassword",
    }

    response = client.post("/api/v1/auth/login", data=login_data)
    print(f"Incorrect password response status: {response.status_code}")
    print(f"Incorrect password response: {response.json()}")

    assert response.status_code == 401, f"Expected 401, got {response.status_code}"
    assert "Incorrect email or password" in response.json()["detail"]
    print("  PASS: test_incorrect_password")


def test_missing_credentials():
    """Test login with missing credentials."""
    response = client.post("/api/v1/auth/login", data={"username": "", "password": ""})
    print(f"Missing credentials response status: {response.status_code}")
    print(f"Missing credentials response: {response.json()}")

    assert response.status_code == 401, f"Expected 401, got {response.status_code}"
    print("  PASS: test_missing_credentials")


def test_password_hashing():
    """Test that passwords are properly hashed."""
    from app.core.database import Base, SessionLocal, engine
    from app.models import User
    from sqlalchemy import inspect

    inspector = inspect(engine)
    if not inspector.has_table('users'):
        Base.metadata.create_all(bind=engine)

    user = SessionLocal().query(User).filter(User.email == "test@example.com").first()
    assert user is not None
    assert pwd_context.verify("testpassword123", user.hashed_password)
    assert not pwd_context.verify("wrongpassword", user.hashed_password)
    print("  PASS: test_password_hashing")


if __name__ == "__main__":
    test_password_hashing()
    test_successful_login()
    test_incorrect_password()
    test_missing_credentials()
    print("\nAll tests passed!")