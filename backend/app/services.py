"""Services module for EnterpriseGenAI business logic."""

from typing import Any

from app.core.database import get_async_db
from app.core.utils import (
    create_jwt_token,
    verify_password,
)
from app.evaluation import run_evaluation_dataset
from app.ml.classification import (
    predict_classification,
    train_classifier,
)
from app.models import Document, User
from app.rag.pipeline import RAGPipeline
from app.schemas import (
    ClassificationResponse,
    RagQueryResponse,
)


def get_user_by_email(db, email: str) -> User | None:
    """Get user by email address."""
    from sqlalchemy import select
    stmt = select(User).where(User.email == email.lower())
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def authenticate_user(db, email: str, password: str) -> User | None:
    """Authenticate a user."""
    user = get_user_by_email(db, email)
    if not user:
        return None

    if verify_password(password, user.hashed_password):
        return user

    return None


def generate_user_token(user: User) -> str:
    """Generate JWT token for a user."""
    return create_jwt_token(subject=user.id)


async def execute_rag_query(query: str, document_ids: list[int] | None = None,
                           user_id: int = None) -> RagQueryResponse:
    """Execute a RAG query with monitoring."""
    pipeline = RAGPipeline()

    # Track the query
    import asyncio
    result = asyncio.get_event_loop().run_until_complete(
        pipeline.query(query=query, document_ids=document_ids)
    )

    # Convert to response schema
    sources = result.get("sources", [])
    citation_info = result.get("citation_info", [])

    rag_response = RagQueryResponse(
        answer=result.get("answer", ""),
        sources=sources,
        context=result.get("context", ""),
        retrieval_metadata=result.get("retrieval_metadata", {}),
        citation_info=citation_info,
    )

    return rag_response


async def execute_classification(document_id: int, features: dict | None = None) -> ClassificationResponse | None:
    """Execute document classification."""
    from sqlalchemy import select

    async for db in [get_async_db()]:
        # Check document exists and user owns it
        stmt = select(Document).where(Document.id == document_id)
        result = await db.execute(stmt)
        doc = result.scalar_one_or_none()

        if not doc:
            return None

        # Train classifier and predict
        model = train_classifier(db)
        prediction, confidence = predict_classification(model, features)

        # Save classification
        from app.models import Classification as ClassificationModel
        db_class = ClassificationModel(
            document_id=document_id,
            predicted_class=prediction,
            confidence=confidence,
            model_version="sklearn-logistic-regression",
            features=features or {},
        )

        db.add(db_class)
        await db.commit()
        await db.refresh(db_class)

        return ClassificationResponse(
            id=db_class.id,
            document_id=db_class.document_id,
            predicted_class=db_class.predicted_class,
            confidence=db_class.confidence,
            model_version=db_class.model_version,
        )


async def execute_evaluation(evaluation_name: str, questions: list[str],
                            ground_truth: dict[str, dict]) -> dict[str, Any]:
    """Execute evaluation pipeline."""

    db = SessionLocal()
    try:
        # Run evaluation
        report = run_evaluation_dataset(
            evaluation_name=evaluation_name,
            questions=questions,
            ground_truth=ground_truth,
            db=db,
        )

        return report
    finally:
        await db.close()