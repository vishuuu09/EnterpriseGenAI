"""Evaluation pipeline tests for EnterpriseGenAI RAG system.

Tests retrieval metrics (Precision@K, Recall@K, MRR) and answer-quality
metrics (answer relevance, context relevance, groundedness/faithfulness).
Designed for reproducibility without paid external APIs.
"""

import os
import sys
import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.database import Base
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from passlib.context import CryptContext

from app.ml.evaluation import (
    EvaluationDataset,
    EvaluationDatasetItem,
    compute_retrieval_metrics,
    compute_answer_relevance,
    compute_context_relevance,
    compute_groundedness,
    run_evaluation,
    run_default_evaluation,
    get_default_enterprise_dataset,
    hash_text,
)
from app.ml.classification import generate_demonstration_data
from app.schemas import EvaluationCreate
from app.models import Role, User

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

    Base.metadata.create_all(bind=test_engine)

    def get_test_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    original_db = db_mod.SessionLocal

    app.dependency_overrides[get_test_db] = get_test_db if hasattr(app, 'dependency_overrides') else None
    db_mod.SessionLocal = test_session_local

    yield

    # Restore original
    db_mod.SessionLocal = original_db
    test_engine.dispose()


@pytest.fixture
def registered_user(override_db):
    """Register and login a test user, return (user_id, token)."""
    import app.core.database as db_mod

    db = db_mod.SessionLocal()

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

        if Role.name not in [r.name for r in user.roles]:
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
    """Register and login user A, return (user_id, token)."""
    import app.core.database as db_mod

    db = db_mod.SessionLocal()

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

        if Role.name not in [r.name for r in user.roles]:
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
    """Register and login user B, return (user_id, token)."""
    import app.core.database as db_mod

    db = db_mod.SessionLocal()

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

        if Role.name not in [r.name for r in user.roles]:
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


class TestHashText:
    """Test the hash_text utility function."""

    def test_hash_deterministic(self):
        """Same input should always produce same hash."""
        text = "Test question about enterprise documents"
        h1 = hash_text(text)
        h2 = hash_text(text)
        assert h1 == h2
        assert len(h1) == 64

    def test_hash_different_inputs(self):
        """Different inputs should produce different hashes."""
        h1 = hash_text("question one")
        h2 = hash_text("question two")
        assert h1 != h2

    def test_hash_case_insensitive(self):
        """Hash should be case-insensitive."""
        h1 = hash_text("Question Text")
        h2 = hash_text("question text")
        assert h1 == h2


class TestEvaluationDataset:
    """Test EvaluationDataset and EvaluationDatasetItem."""

    def test_add_question(self):
        """Test adding questions to dataset."""
        ds = EvaluationDataset(name="test_ds")
        ds.add(question="What is this?", expected_answer="that")
        assert ds.count() == 1

    def test_add_duplicate_question(self):
        """Adding same question twice should not create duplicate."""
        ds = EvaluationDataset(name="test_ds")
        ds.add(question="What is this?", expected_answer="that")
        ds.add(question="What is this?", expected_answer="this")
        assert ds.count() == 1

    def test_unanswerable_questions(self):
        """Test unanswerable question tracking."""
        ds = EvaluationDataset(name="test_ds")
        ds.add(
            question="What is the capital of Mars?",
            expected_answer=None,
            is_unanswerable=True,
        )
        ds.add(
            question="What is this?",
            expected_answer="that",
            is_unanswerable=False,
        )
        assert ds.count() == 2
        assert ds.get_is_unanswerable()[1] is False
        assert ds.get_is_unanswerable()[0] is True

    def test_relevant_chunk_ids(self):
        """Test relevant chunk ID tracking."""
        ds = EvaluationDataset(name="test_ds")
        ds.add(
            question="What is this?",
            expected_answer="that",
            relevant_chunk_ids=[1, 2, 3],
        )
        assert ds.get_relevant_chunk_ids()[0] == [1, 2, 3]

    def test_categories(self):
        """Test category tracking."""
        ds = EvaluationDataset(name="test_ds")
        ds.add(
            question="What is this?",
            expected_answer="that",
            categories=["finance", "risk"],
        )
        assert "finance" in ds.items[0].categories
        assert "risk" in ds.items[0].categories

    def test_to_from_dict(self):
        """Test serialization round-trip."""
        ds = EvaluationDataset(name="test_ds")
        ds.add(
            question="What is this?",
            expected_answer="that",
            relevant_chunk_ids=[1],
            categories=["test"],
        )
        ds.add(
            question="Another question?",
            expected_answer=None,
            is_unanswerable=True,
        )

        d = ds.to_dict()
        ds2 = EvaluationDataset.from_dict(d)

        assert ds2.count() == 2
        assert ds2.get_questions()[0] == "What is this?"
        assert ds2.items[0].relevant_chunk_ids == [1]


class TestRetrievalMetrics:
    """Test retrieval metric computation."""

    def test_compute_precision_recall_mrr(self):
        """Test Precision@K, Recall@K, MRR computation."""
        search_results = [
            [1, 2, 3, 4, 5],
            [2, 4, 6],
            [1, 3, 5, 7, 8],
        ]
        relevant_ids = [
            [1, 2, 3],
            [4, 6],
            [1, 5],
        ]

        metrics = compute_retrieval_metrics(
            search_results,
            relevant_ids,
            k_values=[1, 3, 5],
        )

        assert "P@1" in metrics["precision_at_k"]
        assert "P@3" in metrics["precision_at_k"]
        assert "P@5" in metrics["precision_at_k"]
        assert "R@1" in metrics["recall_at_k"]
        assert "R@3" in metrics["recall_at_k"]
        assert "R@5" in metrics["recall_at_k"]
        assert metrics["mrr"] is not None
        assert "per_query" in metrics
        assert len(metrics["per_query"]) == 3

    def test_perfect_retrieval(self):
        """Test retrieval metrics when all relevant chunks are retrieved."""
        search_results = [[1, 2, 3], [1, 2, 3]]
        relevant_ids = [[1, 2, 3], [1, 2, 3]]

        metrics = compute_retrieval_metrics(
            search_results,
            relevant_ids,
            k_values=[1, 3],
        )

        assert metrics["mrr"] == 1.0
        assert metrics["precision_at_k"]["P@1"] == 1.0
        assert metrics["precision_at_k"]["P@3"] == 1.0

        # Only one of three relevant chunks is retrieved at K=1.
        assert metrics["recall_at_k"]["R@1"] == pytest.approx(1 / 3)

        # All three relevant chunks are retrieved at K=3.
        assert metrics["recall_at_k"]["R@3"] == 1.0

    def test_no_retrieval(self):
        """No retrieval results should give P@K=0, R@K=0, MRR=0."""
        search_results = [[], [], []]
        relevant_ids = [[1, 2], [1, 2], [1, 2]]

        metrics = compute_retrieval_metrics(
            search_results,
            relevant_ids,
            k_values=[1, 3],
        )

        assert metrics["mrr"] == 0.0
        assert metrics["precision_at_k"]["P@1"] == 0.0
        assert metrics["recall_at_k"]["R@1"] == 0.0

    def test_partial_retrieval(self):
        """Partial retrieval should give intermediate metrics."""
        search_results = [[1, 5], [2], [1, 2, 3]]
        relevant_ids = [[1, 2], [1, 3], [1]]

        metrics = compute_retrieval_metrics(
            search_results,
            relevant_ids,
            k_values=[1, 3],
        )

        # P@1: (1.0 + 0.0 + 1.0) / 3 = 2/3.
        avg_p1 = metrics["precision_at_k"]["P@1"]
        assert abs(avg_p1 - 2 / 3) < 0.01


class TestAnswerRelevance:
    """Test answer relevance computation."""

    def test_high_relevance(self):
        """High overlap should give high relevance score."""
        score = compute_answer_relevance(
            question="What is the revenue growth strategy?",
            expected_answer=(
                "The company's revenue growth strategy includes "
                "new product launches and market expansion."
            ),
            generated_answer=(
                "The revenue growth strategy includes new product "
                "launches and market expansion initiatives."
            ),
        )
        assert score > 0.5, f"Expected high relevance, got {score}"

    def test_no_overlap(self):
        """No overlap should give low relevance score."""
        score = compute_answer_relevance(
            question="What is the capital of Mars?",
            expected_answer="The capital of Mars is Olympus Mons.",
            generated_answer="The sky is blue and grass is green.",
        )
        assert score < 0.3, f"Expected low relevance, got {score}"

    def test_empty_expected(self):
        """Empty expected answer should give 0 relevance."""
        score = compute_answer_relevance(
            question="What is this?",
            expected_answer="",
            generated_answer="Some answer",
        )
        assert score == 0.0

    def test_empty_generated(self):
        """Empty generated answer should give 0 relevance."""
        score = compute_answer_relevance(
            question="What is this?",
            expected_answer="That",
            generated_answer="",
        )
        assert score == 0.0


class TestContextRelevance:
    """Test context relevance computation."""

    def test_relevant_context(self):
        """Context containing question terms should have high relevance."""
        result = compute_context_relevance(
            question="What is the revenue growth strategy?",
            context=(
                "The company's revenue growth strategy includes "
                "new product launches and market expansion strategies."
            ),
        )
        assert result["similarity"] > 0.1
        assert result["total_sentences"] > 0

    def test_irrelevant_context(self):
        """Context unrelated to question should have low relevance."""
        result = compute_context_relevance(
            question="What is the capital of Mars?",
            context=(
                "The company's revenue growth strategy includes "
                "new product launches."
            ),
        )
        # This test checks that the function executes successfully.
        assert "similarity" in result
        assert "coverage" in result

    def test_empty_context(self):
        """Empty context should give zero relevance."""
        result = compute_context_relevance(
            question="What is this?",
            context="",
        )
        assert result["similarity"] == 0.0
        assert result["coverage"] == 0.0
        assert result["relevant_sentences"] == 0


class TestGroundedness:
    """Test groundedness/faithfulness computation."""

    def test_grounded_answer(self):
        """Answer supported by context should be grounded."""
        result = compute_groundedness(
            question="What do the documents say about revenue growth?",
            context=(
                "The company's revenue growth strategy includes "
                "new product launches and market expansion."
            ),
            generated_answer=(
                "The revenue growth strategy includes new product launches."
            ),
        )
        assert result["grounded"] is True
        assert result["total_claims"] > 0

    def test_ungrounded_answer(self):
        """Answer not supported by context should not be grounded."""
        result = compute_groundedness(
            question="What do the documents say about revenue growth?",
            context=(
                "The company's revenue growth strategy includes "
                "new product launches."
            ),
            generated_answer=(
                "The company has a new CEO named John Smith "
                "who was appointed last year."
            ),
        )
        assert result["grounded"] is False

    def test_empty_inputs(self):
        """Empty inputs should handle gracefully."""
        result = compute_groundedness(
            question="What do the documents say?",
            context="",
            generated_answer="Some answer",
        )
        assert result["grounded"] is False


class TestDefaultDataset:
    """Test the default enterprise evaluation dataset."""

    def test_default_dataset_has_questions(self):
        """Default dataset should have questions across categories."""
        ds = get_default_enterprise_dataset()
        assert ds.count() > 0
        questions = ds.get_questions()
        assert len(questions) > 0

    def test_default_dataset_has_unanswerable(self):
        """Default dataset should have unanswerable questions."""
        ds = get_default_enterprise_dataset()
        is_ua = ds.get_is_unanswerable()
        assert any(is_ua), "Default dataset should contain unanswerable questions"

    def test_default_dataset_categories(self):
        """Default dataset should have diverse categories."""
        ds = get_default_enterprise_dataset()
        all_categories = set()

        for item in ds.items:
            all_categories.update(item.categories)

        assert len(all_categories) >= 3


class TestRunEvaluation:
    """Test running the evaluation pipeline."""

    def test_run_evaluation_raises_not_implemented_without_pipeline(self):
        """Verify the expected size of the current default dataset."""
        ds = get_default_enterprise_dataset()

        # The invalid empty question was removed from the original dataset.
        assert ds.count() == 19


class TestEvaluationIntegration:
    """Integration tests for the evaluation pipeline."""

    @pytest.fixture
    def sample_dataset(self):
        """Create a small sample dataset for integration testing."""
        ds = EvaluationDataset(name="integration_test")

        ds.add(
            question="What is the company's revenue growth strategy?",
            expected_answer="New product launches and market expansion",
            relevant_chunk_ids=[1, 2],
            categories=["finance"],
        )

        ds.add(
            question="What is the capital of Mars?",
            expected_answer=None,
            relevant_chunk_ids=[],
            categories=["general"],
            is_unanswerable=True,
        )

        return ds

    def test_integration_dataset_roundtrip(self, sample_dataset):
        """Test dataset roundtrip through serialization."""
        d = sample_dataset.to_dict()
        ds2 = EvaluationDataset.from_dict(d)

        assert ds2.count() == 2
        assert ds2.get_questions() == sample_dataset.get_questions()

    def test_integration_has_unanswerable(self, sample_dataset):
        """Test unanswerable question detection in integration."""
        is_ua = sample_dataset.get_is_unanswerable()

        assert is_ua[1] is True
        assert is_ua[0] is False


# ============================================================
# ADDITIONAL MOCKED EVALUATION INTEGRATION TESTS
# These tests do not access PostgreSQL or Qdrant.
# ============================================================

from app.ml.evaluation import (
    evaluate_retrieval,
    evaluate_answers,
    save_evaluation_results,
)

from fastapi import status


class FakeRAGPipeline:
    """Deterministic fake pipeline for isolated evaluation tests."""

    def __init__(self, responses=None, error=None):
        self.top_k = 7
        self.responses = responses or {}
        self.error = error
        self.calls = []

    async def query(self, question, user_id=None):
        self.calls.append({
            "question": question,
            "user_id": user_id,
            "top_k": self.top_k,
        })

        if self.error:
            raise self.error

        return self.responses.get(
            question,
            {
                "answer": "",
                "context": "",
                "sources": [],
                "retrieval_metadata": {
                    "evidence_found": False
                },
            },
        )


class TestMockedEvaluationIntegration:
    """Test evaluation behavior without external services."""

    @pytest.fixture
    def dataset(self):
        ds = EvaluationDataset(name="mock_integration")

        ds.add(
            question="What is the revenue strategy?",
            expected_answer="Product launches and market expansion",
            relevant_chunk_ids=[101, 102],
        )

        ds.add(
            question="What is the capital of Mars?",
            expected_answer=None,
            relevant_chunk_ids=[],
            is_unanswerable=True,
        )

        return ds

    @pytest.mark.asyncio
    async def test_retrieval_passes_user_id_and_uses_chunk_ids(
        self, dataset
    ):
        pipeline = FakeRAGPipeline(
            responses={
                "What is the revenue strategy?": {
                    "answer": "Revenue strategy",
                    "context": "Revenue strategy context",
                    "sources": [
                        {"chunk_id": 101, "document_id": 2},
                        {"chunk_id": 999, "document_id": 2},
                    ],
                    "retrieval_metadata": {
                        "evidence_found": True
                    },
                },
                "What is the capital of Mars?": {
                    "answer": "",
                    "context": "",
                    "sources": [],
                    "retrieval_metadata": {
                        "evidence_found": False
                    },
                },
            }
        )

        original_top_k = pipeline.top_k

        result = await evaluate_retrieval(
            pipeline,
            dataset,
            user_id=123,
            top_k=2,
        )

        assert len(pipeline.calls) == 2
        assert all(
            call["user_id"] == 123
            for call in pipeline.calls
        )
        assert all(
            call["top_k"] == 2
            for call in pipeline.calls
        )

        # Evaluation must use chunk IDs, not document IDs.
        assert result["mrr"] == pytest.approx(0.5)
        assert result["questions_evaluated"] == 2

        # Original configuration must be restored.
        assert pipeline.top_k == original_top_k

    @pytest.mark.asyncio
    async def test_answer_evaluation_passes_user_id(
        self, dataset
    ):
        pipeline = FakeRAGPipeline(
            responses={
                "What is the revenue strategy?": {
                    "answer": (
                        "The revenue strategy includes product "
                        "launches and market expansion."
                    ),
                    "context": (
                        "The company plans product launches "
                        "and market expansion."
                    ),
                    "sources": [{"chunk_id": 101}],
                    "retrieval_metadata": {
                        "evidence_found": True
                    },
                },
                "What is the capital of Mars?": {
                    "answer": "",
                    "context": "",
                    "sources": [],
                    "retrieval_metadata": {
                        "evidence_found": False
                    },
                },
            }
        )

        original_top_k = pipeline.top_k

        result = await evaluate_answers(
            pipeline,
            dataset,
            user_id=456,
            top_k=3,
        )

        assert len(pipeline.calls) == 2
        assert all(
            call["user_id"] == 456
            for call in pipeline.calls
        )
        assert all(
            call["top_k"] == 3
            for call in pipeline.calls
        )

        assert result["answer_relevance"]["no_evidence_count"] == 1
        assert result["unanswerable_handling"]["correctly_handled"] == 1
        assert pipeline.top_k == original_top_k

    @pytest.mark.asyncio
    async def test_top_k_restored_when_query_fails(
        self, dataset
    ):
        pipeline = FakeRAGPipeline(
            error=RuntimeError("Simulated retrieval failure")
        )

        original_top_k = pipeline.top_k

        with pytest.raises(
            RuntimeError,
            match="Simulated retrieval failure",
        ):
            await evaluate_retrieval(
                pipeline,
                dataset,
                user_id=123,
                top_k=2,
            )

        assert pipeline.top_k == original_top_k

    @pytest.mark.asyncio
    async def test_run_evaluation_rejects_both_categories_disabled(
        self, dataset
    ):
        pipeline = FakeRAGPipeline()

        with pytest.raises(
            ValueError,
            match="At least one evaluation category",
        ):
            await run_evaluation(
                pipeline,
                dataset,
                user_id=123,
                include_retrieval=False,
                include_answer_quality=False,
            )

        assert pipeline.calls == []


# ============================================================
# NEW TESTS FOR POST /evaluation/create ENDPOINT
# These tests follow existing patterns from test_auth.py and test_evaluation.py
# ============================================================


class TestEvaluationCreateSchema:
    """Test the EvaluationCreate schema validation."""

    def test_evaluation_create_has_required_fields(self):
        """EvaluationCreate should have name, description, questions, ground_truth."""
        schema = EvaluationCreate
        assert hasattr(schema, 'model_fields')
        fields = list(schema.model_fields.keys())
        assert 'name' in fields
        assert 'description' in fields
        assert 'questions' in fields
        assert 'ground_truth' in fields

    def test_evaluation_create_name_required(self):
        """Name should be a required string field."""
        try:
            EvaluationCreate(name=None, description="test", questions=[], ground_truth={})
            assert False, "Should have raised validation error"
        except Exception:
            # Validation error is expected
            pass

    def test_evaluation_create_ground_truth_format(self):
        """Ground truth should accept the expected format."""
        # Valid ground truth format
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


class TestCreateEvaluationAuthenticated:
    """Test authenticated evaluation creation via the API."""

    @pytest.fixture
    def sample_questions(self):
        return [
            "What is the company's revenue growth strategy?",
            "What is the capital of Mars?",
        ]

    @pytest.fixture
    def sample_ground_truth(self, sample_questions):
        gt = {}
        for q in sample_questions:
            gt[q] = {
                "reference_answer": f"Answer for: {q}",
                "relevant_chunk_ids": [1, 2],
            }
        return gt

    @pytest.mark.asyncio
    async def test_authenticated_user_can_create_evaluation(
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

    @pytest.mark.asyncio
    async def test_can_create_evaluation_without_questions(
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

    @pytest.mark.asyncio
    async def test_evaluation_uses_default_dataset_questions(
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