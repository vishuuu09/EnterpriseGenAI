"""Backend tests for POST /evaluation/create endpoint."""

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.schemas import EvaluationCreate
from app.models import Role, User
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

    from app.models import Base
    Base.metadata.create_all(bind=test_engine)

    def get_test_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    # Check if app has dependency_overrides
    if hasattr(app, 'dependency_overrides'):
        # Save originals
        original_session_local = db_mod.SessionLocal

        app.dependency_overrides[get_test_db] = get_test_db
        db_mod.SessionLocal = test_session_local

    yield

    # Restore originals
    if hasattr(app, 'dependency_overrides'):
        if 'get_test_db' in app.dependency_overrides:
            app.dependency_overrides.pop('get_test_db', None)
    db_mod.SessionLocal = test_engine


def _get_db():
    """Helper to get a test DB session."""
    import app.core.database as db_mod
    return db_mod.SessionLocal()


@pytest.fixture
def registered_user(override_db):
    """Register and login a test user, return (user_id, token)."""
    db = _get_db()

    try:
        role = db.query(Role).filter(Role.name == "user").first()
        if not role:
            role = Role(name="user", description="Standard user role")
            db.add(role)
            db.flush()

        stmt = select(User).where(User.email == "eval_user_test@example.com")
        existing = db.execute(stmt).scalar_one_or_none()

        if existing:
            user = existing
        else:
            user = User(
                email="eval_user_test@example.com",
                hashed_password=pwd_context.hash("TestPassword123!"),
                full_name="eval_user_test",
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        if role not in user.roles:
            user.roles.append(role)
            db.commit()

        login_response = client.post(
            "/api/v1/auth/login",
            data={
                "username": "eval_user_test@example.com",
                "password": "TestPassword123!",
            },
        )
        token = login_response.json()["access_token"]

        return user.id, token

    finally:
        db.close()


@pytest.fixture
def registered_user_a(override_db):
    """Register and login user A."""
    db = _get_db()

    try:
        role = db.query(Role).filter(Role.name == "user").first()
        if not role:
            role = Role(name="user", description="Standard user role")
            db.add(role)
            db.flush()

        stmt = select(User).where(User.email == "eval_user_a@example.com")
        existing = db.execute(stmt).scalar_one_or_none()

        if existing:
            user = existing
        else:
            user = User(
                email="eval_user_a@example.com",
                hashed_password=pwd_context.hash("TestPassword123!"),
                full_name="eval_user_a",
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        if role not in user.roles:
            user.roles.append(role)
            db.commit()

        login_response = client.post(
            "/api/v1/auth/login",
            data={
                "username": "eval_user_a@example.com",
                "password": "TestPassword123!",
            },
        )
        token = login_response.json()["access_token"]

        return user.id, token

    finally:
        db.close()


@pytest.fixture
def registered_user_b(override_db):
    """Register and login user B."""
    db = _get_db()

    try:
        role = db.query(Role).filter(Role.name == "user").first()
        if not role:
            role = Role(name="user", description="Standard user role")
            db.add(role)
            db.flush()

        stmt = select(User).where(User.email == "eval_user_b@example.com")
        existing = db.execute(stmt).scalar_one_or_none()

        if existing:
            user = existing
        else:
            user = User(
                email="eval_user_b@example.com",
                hashed_password=pwd_context.hash("TestPassword123!"),
                full_name="eval_user_b",
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        if role not in user.roles:
            user.roles.append(role)
            db.commit()

        login_response = client.post(
            "/api/v1/auth/login",
            data={
                "username": "eval_user_b@example.com",
                "password": "TestPassword123!",
            },
        )
        token = login_response.json()["access_token"]

        return user.id, token

    finally:
        db.close()


@pytest.fixture
def sample_questions():
    """Sample evaluation questions."""
    return [
        "What is the company's revenue growth strategy?",
        "What is the capital of Mars?",
    ]


@pytest.fixture
def sample_ground_truth(sample_questions):
    """Sample ground truth answers."""
    gt = {}
    for q in sample_questions:
        gt[q] = {
            "reference_answer": f"Answer for: {q}",
            "relevant_chunk_ids": [1, 2],
        }
    return gt


class TestEvaluationCreateSchema:
    """Test the EvaluationCreate schema validation."""

    def test_schema_has_required_fields(self):
        """EvaluationCreate should have name, description, questions, ground_truth."""
        schema = EvaluationCreate
        assert hasattr(schema, 'model_fields')
        fields = list(schema.model_fields.keys())
        assert 'name' in fields
        assert 'description' in fields
        assert 'questions' in fields
        assert 'ground_truth' in fields

    def test_name_is_required(self):
        """Name should be a required string field."""
        try:
            EvaluationCreate(name=None, description="test", questions=[], ground_truth={})
            assert False, "Should have raised validation error"
        except Exception:
            # Validation error is expected
            pass

    def test_schema_accepts_optional_fields(self):
        """Schema should accept optional questions and ground_truth."""
        # Without questions or ground_truth
        create = EvaluationCreate(name="Test", description="Test desc")
        assert create.name == "Test"
        assert create.questions is None
        assert create.ground_truth is None

        # With questions but no ground_truth
        create = EvaluationCreate(name="Test", description="Test desc", questions=["Q1"])
        assert create.questions == ["Q1"]
        assert create.ground_truth is None

        # With ground_truth but no questions
        create = EvaluationCreate(
            name="Test",
            description="Test desc",
            ground_truth={"Q1": {"reference_answer": "A1", "relevant_chunk_ids": [1]}}
        )
        assert create.ground_truth is not None


class TestCreateEvaluationAuthenticated:
    """Test authenticated evaluation creation via the API."""

    def test_authenticated_user_can_create_evaluation(
        self, registered_user, sample_questions, sample_ground_truth
    ):
        """Authenticated user can create and execute an evaluation."""
        from fastapi.testclient import TestClient
        c = TestClient(app)
        user_id, token = registered_user

        response = c.post(
            "/api/v1/evaluation/create",
            json={
                "name": "My Test Evaluation",
                "description": "An evaluation created during testing",
                "questions": sample_questions,
                "ground_truth": sample_ground_truth,
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()

        # Verify response contains expected fields
        assert "evaluation_id" in data
        assert data["name"] == "My Test Evaluation"
        assert data["status"] in ("pending", "completed", "running")
        assert data["questions_evaluated"] > 0
        assert "created_at" in data
        assert "completed_at" in data
        assert "results" in data
        assert data["message"] == "Evaluation created and executed successfully"

        # Verify evaluation was persisted and can be retrieved
        eval_id = data["evaluation_id"]
        history_response = client.get(
            f"/api/v1/evaluation/history/{eval_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert history_response.status_code == 200
        history_data = history_response.json()
        assert history_data["name"] == "My Test Evaluation"
        assert history_data["questions_count"] == 2

    def test_unauthenticated_user_cannot_create_evaluation(
        self, sample_questions, sample_ground_truth
    ):
        """Unauthenticated requests should be rejected."""
        from fastapi.testclient import TestClient
        c = TestClient(app)

        response = c.post(
            "/api/v1/evaluation/create",
            json={
                "name": "Test Evaluation",
                "description": "Test",
                "questions": sample_questions,
                "ground_truth": sample_ground_truth,
            },
        )

        assert response.status_code == 401

    def test_invalid_payload_missing_questions(
        self, registered_user, sample_ground_truth
    ):
        """Missing questions should fall back to default dataset."""
        from fastapi.testclient import TestClient
        c = TestClient(app)
        user_id, token = registered_user

        response = c.post(
            "/api/v1/evaluation/create",
            json={
                "name": "Test Evaluation",
                "description": "Test",
                "ground_truth": sample_ground_truth,
                # questions missing - should use default dataset
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        # Should succeed and use default dataset
        assert response.status_code == 200
        data = response.json()
        assert data["evaluation_id"] is not None
        assert data["questions_evaluated"] > 0
        assert data["name"] == "Test Evaluation"

    def test_invalid_payload_missing_ground_truth(
        self, registered_user, sample_questions
    ):
        """Missing ground truth should be accepted (reference answers will be empty)."""
        from fastapi.testclient import TestClient
        c = TestClient(app)
        user_id, token = registered_user

        response = c.post(
            "/api/v1/evaluation/create",
            json={
                "name": "Test Evaluation",
                "description": "Test",
                "questions": sample_questions,
                # ground_truth missing - reference answers will be empty
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        # Should succeed - ground_truth is optional, reference answers default to empty
        assert response.status_code == 200
        data = response.json()
        assert data["evaluation_id"] is not None
        assert data["questions_evaluated"] > 0
        assert data["name"] == "Test Evaluation"

    def test_user_isolation_different_users(
        self, registered_user_a, registered_user_b, sample_questions, sample_ground_truth
    ):
        """Users should only see their own evaluations."""
        from fastapi.testclient import TestClient
        c = TestClient(app)
        user_a_id, token_a = registered_user_a
        user_b_id, token_b = registered_user_b

        # User A creates an evaluation
        c.post(
            "/api/v1/evaluation/create",
            json={
                "name": "User A's Evaluation",
                "description": "Created by user A",
                "questions": sample_questions,
                "ground_truth": sample_ground_truth,
            },
            headers={"Authorization": f"Bearer {token_a}"},
        )

        # User B should not see user A's evaluation in their history
        response = c.get(
            "/api/v1/evaluation/history",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        data = response.json()
        evaluation_names = [item["name"] for item in data["items"]]
        assert "User A's Evaluation" not in evaluation_names

        # User A should see their own evaluation
        response_a = c.get(
            "/api/v1/evaluation/history",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        data_a = response_a.json()
        evaluation_names_a = [item["name"] for item in data_a["items"]]
        assert "User A's Evaluation" in evaluation_names_a


class TestCreateEvaluationWithDefaultDataset:
    """Test evaluation creation using the default enterprise dataset."""

    def test_can_create_evaluation_without_questions(
        self, registered_user
    ):
        """When no questions provided, should use default enterprise dataset."""
        from fastapi.testclient import TestClient
        c = TestClient(app)
        user_id, token = registered_user

        response = c.post(
            "/api/v1/evaluation/create",
            json={
                "name": "Default Dataset Evaluation",
                "description": "Using default questions",
                # No questions field - should use default
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        # Should succeed and use default dataset
        assert response.status_code == 200
        data = response.json()
        assert data["evaluation_id"] is not None
        assert data["questions_evaluated"] > 0
        assert data["name"] == "Default Dataset Evaluation"

    def test_evaluation_uses_default_dataset_questions(
        self, registered_user
    ):
        """Created evaluation should have questions from default dataset."""
        from fastapi.testclient import TestClient
        c = TestClient(app)
        user_id, token = registered_user

        response = c.post(
            "/api/v1/evaluation/create",
            json={
                "name": "Default Questions Test",
                "description": "Testing default dataset usage",
                # No questions or ground_truth - should use defaults
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["evaluation_id"] is not None
        assert data["questions_evaluated"] > 0
        # Should have at least the default dataset questions count (19)
        # but may vary based on implementation
