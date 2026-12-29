"""API integration tests for document classification."""

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.core.database as db_mod
from app.core.database import Base, get_db
from app.main import app
from app.models import Chunk, Classification, Document


client = TestClient(app)


@pytest.fixture(autouse=True)
def override_db():
    """Use a fresh in-memory SQLite database for every test."""
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    Base.metadata.create_all(bind=test_engine)

    def get_test_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    original_session_local = db_mod.SessionLocal
    app.dependency_overrides[get_db] = get_test_db
    db_mod.SessionLocal = TestSessionLocal

    yield

    app.dependency_overrides.pop(get_db, None)
    db_mod.SessionLocal = original_session_local
    test_engine.dispose()


def register_and_login(email):
    """Register a fresh user and return their ID and access token."""
    password = "TestPassword123!"

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": "Classification Test User",
        },
    )
    assert response.status_code == 201, response.text

    user_id = response.json()["id"]

    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": email,
            "password": password,
        },
    )
    assert response.status_code == 200, response.text

    return user_id, response.json()["access_token"]


def create_document(owner_id, with_chunks=True):
    """Create isolated document and optional extracted text chunks."""
    db = db_mod.SessionLocal()

    try:
        document = Document(
            filename="classification-test.txt",
            original_filename="classification-test.txt",
            file_path="/tmp/classification-test.txt",
            file_type="txt",
            file_size=150,
            status="Processed",
            page_count=1,
            owner_id=owner_id,
        )
        db.add(document)
        db.commit()
        db.refresh(document)

        document_id = document.id

        if with_chunks:
            db.add(
                Chunk(
                    document_id=document_id,
                    content=(
                        "Python software development includes API "
                        "architecture, backend services, database "
                        "integration, and application engineering."
                    ),
                    chunk_index=0,
                    char_start=0,
                    char_end=130,
                    page_number=1,
                )
            )
            db.commit()

        return document_id

    finally:
        db.close()


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_classification_requires_authentication():
    response = client.post(
        "/api/v1/classifications",
        json={"document_id": 1},
    )

    assert response.status_code in (401, 403)


def test_classification_returns_404_for_missing_document():
    _, token = register_and_login("missing-doc@example.com")

    response = client.post(
        "/api/v1/classifications",
        json={"document_id": 9999},
        headers=auth_headers(token),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found"


def test_user_cannot_classify_another_users_document():
    owner_id, _ = register_and_login("document-owner@example.com")
    _, other_token = register_and_login("other-user@example.com")

    document_id = create_document(owner_id)

    response = client.post(
        "/api/v1/classifications",
        json={"document_id": document_id},
        headers=auth_headers(other_token),
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Not authorized to classify this document"
    )


def test_classification_returns_422_when_document_has_no_text():
    user_id, token = register_and_login("empty-doc@example.com")
    document_id = create_document(user_id, with_chunks=False)

    response = client.post(
        "/api/v1/classifications",
        json={"document_id": document_id},
        headers=auth_headers(token),
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "No extracted document text is available for classification"
    )


def test_owner_can_classify_document_with_extracted_text():
    user_id, token = register_and_login("success@example.com")
    document_id = create_document(user_id)

    response = client.post(
        "/api/v1/classifications",
        json={
            "document_id": document_id,
            "features": {"source": "integration_test"},
        },
        headers=auth_headers(token),
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["document_id"] == document_id
    assert result["predicted_class"] == "technical"
    assert 0.0 <= result["confidence"] <= 1.0
    assert result["model_version"] == "tfidf-logreg-demo-v2"
    assert result["id"] is not None


def test_successful_classification_is_persisted():
    user_id, token = register_and_login("persistence@example.com")
    document_id = create_document(user_id)

    response = client.post(
        "/api/v1/classifications",
        json={"document_id": document_id},
        headers=auth_headers(token),
    )

    assert response.status_code == 200, response.text

    db = db_mod.SessionLocal()
    try:
        saved = (
            db.query(Classification)
            .filter(Classification.document_id == document_id)
            .all()
        )

        assert len(saved) == 1
        assert saved[0].predicted_class == "technical"
        assert saved[0].model_version == "tfidf-logreg-demo-v2"
        assert saved[0].features == {
            "source": "stored_document_chunks"
        }
    finally:
        db.close()
