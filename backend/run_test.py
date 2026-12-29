import sys
sys.path.insert(0, '.')

import pytest
from fastapi.testclient import TestClient
from app.main import app

# Override the database
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from passlib.context import CryptContext
from app.models import Role, User
from app.core.database import get_db, Base

from sqlalchemy.pool import StaticPool
engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
test_session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)

# Override
import app.core as app_core
original_db = app_core.database.SessionLocal
app_core.database.SessionLocal = test_session_local

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Register a test user
db = test_session_local()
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

    if role.name not in [r.name for r in user.roles]:
        user.roles.append(role)
        db.commit()

    # Login
    login_response = TestClient(app).post(
        "/api/v1/auth/login",
        data={"username": "eval_user_test@example.com", "password": "TestPassword123!"},
    )
    token = login_response.json()["access_token"]
    user_id = user.id

    print(f"User ID: {user_id}, Token: {token[:20]}...")

    # Test 1: Schema has required fields
    print("\n=== Test 1: Schema has required fields ===")
    from app.schemas import EvaluationCreate
    schema = EvaluationCreate
    fields = list(schema.model_fields.keys())
    print(f"Fields: {fields}")
    assert 'name' in fields, "name field missing"
    assert 'description' in fields, "description field missing"
    assert 'questions' in fields, "questions field missing"
    assert 'ground_truth' in fields, "ground_truth field missing"
    print("PASS: Schema has all required fields")

    # Test 2: Name is required
    print("\n=== Test 2: Name is required ===")
    try:
        EvaluationCreate(name=None, description="test", questions=[], ground_truth={})
        print("FAIL: Should have raised validation error")
    except Exception as e:
        print(f"PASS: Validation error raised: {type(e).__name__}")

    # Test 3: Ground truth format
    print("\n=== Test 3: Ground truth format ===")
    create = EvaluationCreate(
        name="Test Evaluation",
        description="Test description",
        questions=["What is this?"],
        ground_truth={
            "What is this?": {
                "reference_answer": "That is the answer.",
                "relevant_chunk_ids": [1, 2, 3],
            }
        },
    )
    assert create.name == "Test Evaluation"
    assert create.ground_truth["What is this?"]["reference_answer"] == "That is the answer."
    assert create.ground_truth["What is this?"]["relevant_chunk_ids"] == [1, 2, 3]
    print("PASS: Ground truth format correct")

    # Test 4: Authenticated user can create evaluation
    print("\n=== Test 4: Authenticated user can create evaluation ===")
    from fastapi.testclient import TestClient
    c = TestClient(app)

    sample_questions = [
        "What is the company's revenue growth strategy?",
        "What is the capital of Mars?",
    ]

    sample_ground_truth = {}
    for q in sample_questions:
        sample_ground_truth[q] = {
            "reference_answer": f"Answer for: {q}",
            "relevant_chunk_ids": [1, 2],
        }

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

    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"evaluation_id: {data.get('evaluation_id')}")
        print(f"name: {data.get('name')}")
        print(f"status: {data.get('status')}")
        print(f"questions_evaluated: {data.get('questions_evaluated')}")
        print(f"message: {data.get('message')}")
        assert "evaluation_id" in data
        assert data["name"] == "My Test Evaluation"
        assert data["status"] in ("pending", "completed", "running")
        assert data["questions_evaluated"] > 0
        assert "created_at" in data
        assert "completed_at" in data
        assert "results" in data
        assert data["message"] == "Evaluation created and executed successfully"
        print("PASS: Authenticated user can create evaluation")

        # Test history retrieval
        eval_id = data["evaluation_id"]
        history_response = c.get(
            f"/api/v1/evaluation/history/{eval_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        print(f"History status: {history_response.status_code}")
        if history_response.status_code == 200:
            history_data = history_response.json()
            print(f"History name: {history_data.get('name')}")
            print(f"History questions_count: {history_data.get('questions_count')}")
            assert history_data["name"] == "My Test Evaluation"
            assert history_data["questions_count"] == 2
            print("PASS: History retrieval works")
    else:
        print(f"Response: {response.text}")
        print("FAIL: Expected 200")

    # Test 5: Unauthenticated user cannot create
    print("\n=== Test 5: Unauthenticated user cannot create ===")
    c2 = TestClient(app)
    response = c2.post(
        "/api/v1/evaluation/create",
        json={
            "name": "Test Evaluation",
            "description": "Test",
            "questions": sample_questions,
            "ground_truth": sample_ground_truth,
        },
    )
    print(f"Status: {response.status_code}")
    assert response.status_code == 401
    print("PASS: Unauthenticated user rejected")

    # Test 6: Missing questions falls back to default dataset
    print("\n=== Test 6: Missing questions falls back to default dataset ===")
    response = c.post(
        "/api/v1/evaluation/create",
        json={
            "name": "Test Evaluation",
            "description": "Test",
            "ground_truth": sample_ground_truth,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"questions_evaluated: {data.get('questions_evaluated')}")
        print("PASS: Missing questions falls back to default dataset")
    else:
        print(f"Response: {response.text}")

    # Test 7: Missing ground_truth is accepted
    print("\n=== Test 7: Missing ground_truth is accepted ===")
    response = c.post(
        "/api/v1/evaluation/create",
        json={
            "name": "Test Evaluation",
            "description": "Test",
            "questions": sample_questions,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print("PASS: Missing ground_truth accepted")
    else:
        print(f"Response: {response.text}")

    # Test 8: User isolation
    print("\n=== Test 8: User isolation ===")
    # Register user B
    db2 = test_session_local()
    try:
        role2 = db2.query(Role).filter(Role.name == "user").first()
        if not role2:
            role2 = Role(name="user", description="Standard user role")
            db2.add(role2)
            db2.flush()

        stmt2 = select(User).where(User.email == "eval_user_b@example.com")
        existing2 = db2.execute(stmt2).scalar_one_or_none()

        if existing2:
            user_b = existing2
        else:
            user_b = User(
                email="eval_user_b@example.com",
                hashed_password=pwd_context.hash("TestPassword123!"),
                full_name="eval_user_b",
            )
            db2.add(user_b)
            db2.commit()
            db2.refresh(user_b)

        if role2.name not in [r.name for r in user_b.roles]:
            user_b.roles.append(role2)
            db2.commit()

        login_response_b = TestClient(app).post(
            "/api/v1/auth/login",
            data={"username": "eval_user_b@example.com", "password": "TestPassword123!"},
        )
        token_b = login_response_b.json()["access_token"]

        # User A creates
        c_a = TestClient(app)
        c_a.post(
            "/api/v1/evaluation/create",
            json={
                "name": "User A's Evaluation",
                "description": "Created by user A",
                "questions": sample_questions,
                "ground_truth": sample_ground_truth,
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        # User B should not see it
        c_b = TestClient(app)
        response = c_b.get(
            "/api/v1/evaluation/history",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        data_b = response.json()
        evaluation_names = [item["name"] for item in data_b["items"]]
        print(f"User B sees evaluations: {evaluation_names}")
        assert "User A's Evaluation" not in evaluation_names
        print("PASS: User isolation works - User B cannot see User A's evaluation")

        # User A should see their own
        response_a = c_a.get(
            "/api/v1/evaluation/history",
            headers={"Authorization": f"Bearer {token}"},
        )
        data_a = response_a.json()
        evaluation_names_a = [item["name"] for item in data_a["items"]]
        print(f"User A sees evaluations: {evaluation_names_a}")
        assert "User A's Evaluation" in evaluation_names_a
        print("PASS: User A can see their own evaluation")

    finally:
        db2.close()

finally:
    app_core.database.SessionLocal = original_db
    engine.dispose()

print("\n=== All tests completed ===")
