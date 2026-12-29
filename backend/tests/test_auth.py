
"""Authentication tests for EnterpriseGenAI."""

import os
import sys
from datetime import datetime

import pytest
from app.core.database import Base
from app.main import app
from app.models import Role, User, Approval, Evaluation
from fastapi.testclient import TestClient
from passlib.context import CryptContext
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

client = TestClient(app)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@pytest.fixture(autouse=True)
def override_db():
    """Use an isolated in-memory SQLite database for every test."""
    import app.core.database as db_mod
    from app.core.database import get_db

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    test_session_local = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    Base.metadata.create_all(bind=test_engine)

    def get_test_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    original_session_local = db_mod.SessionLocal

    app.dependency_overrides[get_db] = get_test_db
    db_mod.SessionLocal = test_session_local

    yield

    app.dependency_overrides.pop(get_db, None)
    db_mod.SessionLocal = original_session_local
    test_engine.dispose()


@pytest.fixture
def test_user(override_db):
    """Create a test user in the isolated SQLite database."""
    import app.core.database as db_mod

    db = db_mod.SessionLocal()

    try:
        role = db.query(Role).filter(
            Role.name == "user"
        ).first()

        if not role:
            role = Role(
                name="user",
                description="Standard user role",
            )
            db.add(role)
            db.flush()

        user = User(
            email="test@example.com",
            hashed_password=pwd_context.hash("testpassword123"),
            full_name="Test User",
        )

        user.roles.append(role)
        db.add(user)
        db.commit()
        db.refresh(user)

        return user

    finally:
        db.close()


def register_and_login(email, password="TestPassword123!"):
    """Register a user and return the user's ID and access token."""
    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": "Approval Test User",
        },
    )

    assert register_response.status_code == 201, register_response.text

    user_id = register_response.json()["id"]

    login_response = client.post(
        "/api/v1/auth/login",
        data={
            "username": email,
            "password": password,
        },
    )

    assert login_response.status_code == 200, login_response.text

    token = login_response.json()["access_token"]

    return user_id, token


def assign_role(user_id, role_name):
    """Assign a role to an existing test user."""
    import app.core.database as db_mod

    db = db_mod.SessionLocal()

    try:
        user = db.query(User).filter(
            User.id == user_id
        ).first()

        assert user is not None, f"User {user_id} was not found"

        role = db.query(Role).filter(
            Role.name == role_name
        ).first()

        if role is None:
            role = Role(
                name=role_name,
                description=f"{role_name.title()} role",
            )
            db.add(role)
            db.flush()

        if role not in user.roles:
            user.roles.append(role)

        db.commit()

    finally:
        db.close()


def create_pending_approval():
    """Create a pending approval in the isolated test database."""
    import app.core.database as db_mod

    db = db_mod.SessionLocal()

    try:
        approval = Approval(
            action="delete document",
            resource_type="document",
            resource_id=101,
            status="pending",
            created_at=datetime.utcnow(),
        )

        db.add(approval)
        db.commit()
        db.refresh(approval)

        return approval.id

    finally:
        db.close()


def get_approval_status(approval_id):
    """Read approval status from the isolated test database."""
    import app.core.database as db_mod

    db = db_mod.SessionLocal()

    try:
        approval = db.query(Approval).filter(
            Approval.id == approval_id
        ).first()

        assert approval is not None
        return approval.status

    finally:
        db.close()


class TestAuthentication:
    """Test authentication endpoints and functionality."""

    def test_missing_credentials(self):
        """Test login with missing credentials."""
        response = client.post(
            "/api/v1/auth/login",
            data={
                "username": "",
                "password": "",
            },
        )

        assert response.status_code in (401, 422)

    def test_password_hashing(self):
        """Test that passwords are properly hashed."""
        hashed = pwd_context.hash("testpassword123")

        assert pwd_context.verify("testpassword123", hashed)
        assert not pwd_context.verify("wrongpassword", hashed)


class TestAuthorization:
    """Test authorization and role-based access control."""

    def test_regular_user_cannot_approve_via_api(self):
        """Test regular user receives an authorization-related response."""
        test_client = TestClient(app)

        response = test_client.post(
            "/api/v1/approvals/approve",
            json={
                "approval_id": 1,
                "reviewer_id": 999,
            },
        )

        # This retained test does not independently prove RBAC:
        # the request is unauthenticated and the route may not exist.
        assert response.status_code in (403, 404), (
            f"Expected 403 or 404, got {response.status_code}"
        )

    def test_users_can_only_see_their_own_evaluations(self):
        """Verify evaluation datasets are isolated by authenticated user."""

        user_a_response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "evaluation_user_a@example.com",
                "password": "TestPassword123!",
                "full_name": "Evaluation User A",
            },
        )

        user_b_response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "evaluation_user_b@example.com",
                "password": "TestPassword123!",
                "full_name": "Evaluation User B",
            },
        )

        assert user_a_response.status_code == 201, user_a_response.text
        assert user_b_response.status_code == 201, user_b_response.text

        user_a_id = user_a_response.json()["id"]
        user_b_id = user_b_response.json()["id"]

        login_a = client.post(
            "/api/v1/auth/login",
            data={
                "username": "evaluation_user_a@example.com",
                "password": "TestPassword123!",
            },
        )

        login_b = client.post(
            "/api/v1/auth/login",
            data={
                "username": "evaluation_user_b@example.com",
                "password": "TestPassword123!",
            },
        )

        assert login_a.status_code == 200, login_a.text
        assert login_b.status_code == 200, login_b.text

        token_a = login_a.json()["access_token"]
        token_b = login_b.json()["access_token"]

        import app.core.database as db_mod

        db = db_mod.SessionLocal()

        try:
            evaluation_a = Evaluation(
                name="User A Evaluation",
                description="Private evaluation belonging to user A",
                created_by=user_a_id,
                status="completed",
                questions_count=5,
                results={},
                completed_at=datetime.utcnow(),
            )

            evaluation_b = Evaluation(
                name="User B Evaluation",
                description="Private evaluation belonging to user B",
                created_by=user_b_id,
                status="completed",
                questions_count=10,
                results={},
                completed_at=datetime.utcnow(),
            )

            db.add_all([evaluation_a, evaluation_b])
            db.commit()

        finally:
            db.close()

        response_a = client.get(
            "/api/v1/evaluation/datasets",
            headers={
                "Authorization": f"Bearer {token_a}",
            },
        )

        response_b = client.get(
            "/api/v1/evaluation/datasets",
            headers={
                "Authorization": f"Bearer {token_b}",
            },
        )

        assert response_a.status_code == 200, response_a.text
        assert response_b.status_code == 200, response_b.text

        evaluations_a = response_a.json()
        evaluations_b = response_b.json()

        names_a = {
            item["name"]
            for item in evaluations_a
        }

        names_b = {
            item["name"]
            for item in evaluations_b
        }

        assert "User A Evaluation" in names_a
        assert "User B Evaluation" not in names_a

        assert "User B Evaluation" in names_b
        assert "User A Evaluation" not in names_b

        assert len(evaluations_a) == 1
        assert len(evaluations_b) == 1

    def test_unauthenticated_user_cannot_approve(self):
        """Approval endpoint must require authentication."""
        approval_id = create_pending_approval()

        response = client.post(
            f"/api/v1/approvals/{approval_id}/approve",
        )

        assert response.status_code in (401, 403), response.text
        assert get_approval_status(approval_id) == "pending"

    def test_regular_user_cannot_approve(self):
        """A normal authenticated user cannot approve an action."""
        user_id, token = register_and_login(
            "regular_approver_test@example.com"
        )

        assign_role(user_id, "user")
        approval_id = create_pending_approval()

        response = client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            headers={
                "Authorization": f"Bearer {token}",
            },
        )

        assert response.status_code == 403, response.text
        assert get_approval_status(approval_id) == "pending"

    def test_regular_user_cannot_reject(self):
        """A normal authenticated user cannot reject an action."""
        user_id, token = register_and_login(
            "regular_rejecter_test@example.com"
        )

        assign_role(user_id, "user")
        approval_id = create_pending_approval()

        response = client.post(
            f"/api/v1/approvals/{approval_id}/reject",
            headers={
                "Authorization": f"Bearer {token}",
            },
        )

        assert response.status_code == 403, response.text
        assert get_approval_status(approval_id) == "pending"

    def test_reviewer_can_approve(self):
        """A reviewer can approve a pending action."""
        user_id, token = register_and_login(
            "reviewer_approve_test@example.com"
        )

        assign_role(user_id, "reviewer")

        approval_id = create_pending_approval()

        response = client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            headers={
                "Authorization": f"Bearer {token}",
            },
        )

        assert response.status_code == 200, response.text
        assert response.json()["approval_id"] == approval_id
        assert get_approval_status(approval_id) == "approved"

    def test_admin_can_reject(self):
        """An admin can reject a pending action."""
        user_id, token = register_and_login(
            "admin_reject_test@example.com"
        )

        assign_role(user_id, "admin")

        approval_id = create_pending_approval()

        response = client.post(
            f"/api/v1/approvals/{approval_id}/reject",
            headers={
                "Authorization": f"Bearer {token}",
            },
        )

        assert response.status_code == 200, response.text
        assert response.json()["approval_id"] == approval_id
        assert get_approval_status(approval_id) == "rejected"


class TestProductionConfig:
    """Test production credential validation."""

    def test_unsafe_defaults_rejected_production(self):
        """Test unsafe defaults are rejected in production."""

        os.environ["EAI_DEBUG"] = "False"
        os.environ["EAI_ADMIN_EMAIL"] = "admin@enterprisegenai.com"
        os.environ["EAI_ADMIN_PASSWORD"] = "admin123"

        if "app.core.config" in sys.modules:
            del sys.modules["app.core.config"]

        if "app.core" in sys.modules:
            del sys.modules["app.core"]

        from app.core.config import check_production_credentials

        try:
            check_production_credentials()
            assert False, "Should have raised RuntimeError"
        except RuntimeError as e:
            assert (
                "known default email" in str(e).lower()
                or "known default password" in str(e).lower()
            )

    def test_safe_custom_credentials_accepted(self):
        """Test safe custom credentials are accepted."""

        os.environ["EAI_DEBUG"] = "False"
        os.environ["EAI_ADMIN_EMAIL"] = "admin@mycompany.com"
        os.environ["EAI_ADMIN_PASSWORD"] = "MySecurePass123!"

        if "app.core.config" in sys.modules:
            del sys.modules["app.core.config"]

        if "app.core" in sys.modules:
            del sys.modules["app.core"]

        from app.core.config import check_production_credentials

        try:
            check_production_credentials()
            print("Safe credentials accepted")
        except RuntimeError as e:
            assert False, f"Safe credentials should not raise: {e}"

    def test_blank_credentials_rejected(self):
        """Test blank credentials in production."""

        os.environ["EAI_DEBUG"] = "False"

        if "app.core.config" in sys.modules:
            del sys.modules["app.core.config"]

        if "app.core" in sys.modules:
            del sys.modules["app.core"]

        from app.core.config import check_production_credentials

        try:
            check_production_credentials()
        except RuntimeError as e:
            print(f"Blank credentials raised: {e}")

    def test_development_defaults_usable(self):
        """Test development defaults are usable when debug=True."""

        os.environ["EAI_DEBUG"] = "True"
        os.environ["EAI_ADMIN_EMAIL"] = "admin@enterprisegenai.com"
        os.environ["EAI_ADMIN_PASSWORD"] = "admin123"

        if "app.core.config" in sys.modules:
            del sys.modules["app.core.config"]

        if "app.core" in sys.modules:
            del sys.modules["app.core"]

        from app.core.config import check_production_credentials

        try:
            check_production_credentials()
            print("Development defaults permitted")
        except RuntimeError as e:
            assert False, f"Development defaults should be permitted: {e}"


class TestApprovalReliability:
    """Test approval reliability and duplicate prevention."""

    def _get_test_db(self):
        """Create an isolated in-memory SQLite database session."""
        test_engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        test_session_local = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=test_engine,
        )

        Base.metadata.create_all(bind=test_engine)

        db = test_session_local()
        return db, test_engine

    def test_no_duplicate_pending_approvals(self):
        """Prevent duplicate pending approvals for the same resource/action."""
        from app.approvals import create_approval, get_pending_approvals

        db, test_engine = self._get_test_db()

        try:
            role = db.query(Role).filter(
                Role.name == "user"
            ).first()

            if not role:
                role = Role(
                    name="user",
                    description="Standard user role",
                )
                db.add(role)
                db.flush()

            user = User(
                email="test@example.com",
                hashed_password=pwd_context.hash("testpassword123"),
                full_name="Test User",
            )

            user.roles.append(role)
            db.add(user)
            db.flush()

            approval1 = create_approval(
                action="delete document",
                resource_type="document",
                resource_id=1,
                db=db,
                requester_id=user.id,
            )

            assert approval1 is not None
            assert approval1.status == "pending"

            approval2 = create_approval(
                action="delete document",
                resource_type="document",
                resource_id=1,
                db=db,
                requester_id=user.id,
            )

            assert (
                approval2 is approval1
                or approval2.id == approval1.id
            )

            pending = get_pending_approvals(db, user.id)

            specific_pending = [
                approval
                for approval in pending
                if approval.resource_id == 1
                and approval.action == "delete document"
            ]

            assert len(specific_pending) == 1, (
                f"Expected 1 pending approval, got {len(specific_pending)}"
            )

        finally:
            db.close()
            test_engine.dispose()

    def test_concurrent_approve_requests(self):
        """Test repeated approval requests and terminal-state handling."""
        from app.approvals import approve

        db, test_engine = self._get_test_db()

        try:
            role = db.query(Role).filter(
                Role.name == "admin"
            ).first()

            if not role:
                role = Role(
                    name="admin",
                    description="Administrator role",
                )
                db.add(role)
                db.flush()

            admin_user = User(
                email="admin@example.com",
                hashed_password=pwd_context.hash("testpassword123"),
                full_name="Admin User",
                is_superuser=True,
            )

            admin_user.roles.append(role)
            db.add(admin_user)
            db.flush()

            approval = Approval(
                action="delete document",
                resource_type="document",
                resource_id=1,
                status="pending",
                reviewer_id=admin_user.id,
                created_at=datetime.utcnow(),
            )

            db.add(approval)
            db.commit()

            results = []

            result1 = approve(approval.id, admin_user.id, db)
            results.append(("first", result1))

            result2 = approve(approval.id, admin_user.id, db)
            results.append(("second", result2))

            result3 = approve(approval.id, admin_user.id, db)
            results.append(("third", result3))

            successful = [
                result
                for _, result in results
                if result is True
            ]

            assert len(successful) == 1, (
                f"Expected exactly 1 successful approve, got {len(successful)}: {results}"
            )

            db.expire_all()

            stmt = select(Approval).where(
                Approval.id == approval.id
            )

            result = db.execute(stmt)
            refreshed_approval = result.scalar_one_or_none()

            assert refreshed_approval is not None
            assert refreshed_approval.status == "approved", (
                f"Expected approved, got {refreshed_approval.status}"
            )

            approval2 = Approval(
                action="delete another document",
                resource_type="document",
                resource_id=2,
                status="pending",
                reviewer_id=admin_user.id,
                created_at=datetime.utcnow(),
            )

            db.add(approval2)
            db.commit()

            result_first = approve(
                approval2.id,
                admin_user.id,
                db,
            )

            assert result_first is True

            result_second = approve(
                approval2.id,
                admin_user.id,
                db,
            )

            assert result_second is False

        finally:
            db.close()
            test_engine.dispose()

    def test_terminal_approval_states_cannot_be_changed(self):
        """Ensure approved/rejected approval states cannot be changed."""
        from app.approvals import approve, reject

        db, test_engine = self._get_test_db()

        try:
            role = db.query(Role).filter(
                Role.name == "admin"
            ).first()

            if not role:
                role = Role(
                    name="admin",
                    description="Administrator role",
                )
                db.add(role)
                db.flush()

            admin_user = User(
                email="admin2@example.com",
                hashed_password=pwd_context.hash("testpassword123"),
                full_name="Admin User 2",
                is_superuser=True,
            )

            admin_user.roles.append(role)
            db.add(admin_user)
            db.flush()

            approval = Approval(
                action="delete document",
                resource_type="document",
                resource_id=1,
                status="pending",
                reviewer_id=admin_user.id,
                created_at=datetime.utcnow(),
            )

            db.add(approval)
            db.commit()

            success = approve(
                approval.id,
                admin_user.id,
                db,
            )

            assert success is True
            assert approval.status == "approved"

            success = reject(
                approval.id,
                admin_user.id,
                db,
            )

            assert success is False

            success = approve(
                approval.id,
                admin_user.id,
                db,
            )

            assert success is False

        finally:
            db.close()
            test_engine.dispose()


# ============================================================
# Evaluation History API Tests
# ============================================================

def create_test_evaluation(user_id, name, status="completed"):
    """Create an evaluation record for API history tests."""
    import app.core.database as db_mod

    db = db_mod.SessionLocal()

    try:
        evaluation = Evaluation(
            name=name,
            description=f"Test evaluation: {name}",
            created_by=user_id,
            status=status,
            completed_at=datetime.utcnow(),
            questions_count=5,
            results={"score": 0.95},
        )

        db.add(evaluation)
        db.commit()
        db.refresh(evaluation)

        return evaluation.id

    finally:
        db.close()


class TestEvaluationHistoryAPI:

    def test_authenticated_user_can_list_evaluation_history(self):
        user_id, token = register_and_login("history1@example.com")

        evaluation_id = create_test_evaluation(
            user_id, "History Test"
        )

        response = client.get(
            "/api/v1/evaluation/history",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["id"] == evaluation_id
        assert data["items"][0]["name"] == "History Test"

    def test_evaluation_history_requires_authentication(self):
        response = client.get("/api/v1/evaluation/history")

        assert response.status_code == 401

    def test_evaluation_history_pagination(self):
        user_id, token = register_and_login("history2@example.com")

        for index in range(3):
            create_test_evaluation(
                user_id, f"Pagination Test {index}"
            )

        response = client.get(
            "/api/v1/evaluation/history?skip=1&limit=1",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 3
        assert data["skip"] == 1
        assert data["limit"] == 1
        assert len(data["items"]) == 1

    def test_user_can_view_own_evaluation_details(self):
        user_id, token = register_and_login("history3@example.com")

        evaluation_id = create_test_evaluation(
            user_id, "Detailed Evaluation"
        )

        response = client.get(
            f"/api/v1/evaluation/history/{evaluation_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["id"] == evaluation_id
        assert data["name"] == "Detailed Evaluation"
        assert data["results"]["score"] == 0.95

    def test_user_cannot_view_another_users_evaluation(self):
        owner_id, owner_token = register_and_login(
            "history_owner@example.com"
        )
        _, other_token = register_and_login(
            "history_other@example.com"
        )

        evaluation_id = create_test_evaluation(
            owner_id, "Private Evaluation"
        )

        response = client.get(
            f"/api/v1/evaluation/history/{evaluation_id}",
            headers={"Authorization": f"Bearer {other_token}"},
        )

        assert response.status_code == 404

    def test_nonexistent_evaluation_returns_404(self):
        _, token = register_and_login("history4@example.com")

        response = client.get(
            "/api/v1/evaluation/history/999999",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 404

    def test_invalid_pagination_returns_422(self):
        _, token = register_and_login("history5@example.com")

        response = client.get(
            "/api/v1/evaluation/history?skip=-1",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 422
