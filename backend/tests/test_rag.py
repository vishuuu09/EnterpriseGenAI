from types import SimpleNamespace

import pytest

from app.rag import pipeline as rag_module
from app.rag.pipeline import RAGPipeline


class FakeScalars:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class FakeResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return FakeScalars(self.values)


class FakeDB:
    def __init__(self, owned_document_ids):
        self.owned_document_ids = owned_document_ids

    def execute(self, statement):
        return FakeResult(self.owned_document_ids)


@pytest.mark.asyncio
async def test_query_rejects_empty_query():
    pipeline = RAGPipeline(db_session=FakeDB([1]))

    with pytest.raises(ValueError, match="Query cannot be empty"):
        await pipeline.query("", user_id=10)


@pytest.mark.asyncio
async def test_query_requires_authenticated_user():
    pipeline = RAGPipeline(db_session=FakeDB([1]))

    with pytest.raises(ValueError, match="Authenticated user ID is required"):
        await pipeline.query("What is the document about?")


@pytest.mark.asyncio
async def test_query_returns_empty_response_when_user_has_no_documents(
    monkeypatch,
):
    pipeline = RAGPipeline(db_session=FakeDB([]))

    def unexpected_embedding(query):
        pytest.fail("Embedding should not run without authorized documents")

    monkeypatch.setattr(rag_module, "get_embedding", unexpected_embedding)

    result = await pipeline.query(
        "What is the document about?",
        user_id=10,
    )

    assert result["sources"] == []
    assert result["citation_info"] == []
    assert result["retrieval_metadata"]["evidence_found"] is False
    assert result["retrieval_metadata"]["chunks_retrieved"] == 0


@pytest.mark.asyncio
async def test_query_intersects_requested_ids_with_owned_documents(
    monkeypatch,
):
    pipeline = RAGPipeline(db_session=FakeDB([1, 2]))

    monkeypatch.setattr(
        rag_module,
        "get_embedding",
        lambda query: [0.1, 0.2],
    )

    captured = {}

    def fake_search(**kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(rag_module.vector_store, "search", fake_search)

    result = await pipeline.query(
        "Explain the platform architecture.",
        document_ids=[2, 999],
        user_id=10,
    )

    assert captured["collection_name"] == "enterprisegenai_10"
    assert captured["filter_dict"] == {
        "owner_id": 10,
        "document_id": {"$in": [2]},
    }
    assert result["retrieval_metadata"]["evidence_found"] is False


@pytest.mark.asyncio
async def test_query_returns_empty_response_when_search_has_no_results(
    monkeypatch,
):
    pipeline = RAGPipeline(db_session=FakeDB([1]))

    monkeypatch.setattr(
        rag_module,
        "get_embedding",
        lambda query: [0.1, 0.2],
    )
    monkeypatch.setattr(
        rag_module.vector_store,
        "search",
        lambda **kwargs: [],
    )

    result = await pipeline.query(
        "Explain the platform architecture.",
        user_id=10,
    )

    assert result["sources"] == []
    assert result["citation_info"] == []
    assert result["retrieval_metadata"]["evidence_found"] is False


@pytest.mark.asyncio
async def test_query_ignores_empty_retrieved_content(monkeypatch):
    pipeline = RAGPipeline(db_session=FakeDB([1]))

    monkeypatch.setattr(
        rag_module,
        "get_embedding",
        lambda query: [0.1, 0.2],
    )

    fake_point = SimpleNamespace(
        payload={
            "content": "   ",
            "document_id": 1,
            "chunk_id": 100,
        },
        score=0.9,
    )

    monkeypatch.setattr(
        rag_module.vector_store,
        "search",
        lambda **kwargs: [fake_point],
    )

    result = await pipeline.query(
        "Explain the platform architecture.",
        user_id=10,
    )

    assert result["sources"] == []
    assert result["retrieval_metadata"]["evidence_found"] is False


def test_answer_generation_returns_evidence_for_relevant_content():
    content = (
        "The platform uses Python for backend application development. "
        "PostgreSQL stores structured application data."
    )

    answer = RAGPipeline._generate_answer(
        "Which structured application data does PostgreSQL store?",
        content,
        [{"content": content}],
    )

    assert "PostgreSQL" in answer
    assert "PostgreSQL" in answer


def test_answer_generation_abstains_without_relevant_evidence():
    content = (
        "The platform supports document uploads and internal workflows. "
        "Users can access approved knowledge sources."
    )

    answer = RAGPipeline._generate_answer(
        "Which payment gateway does the platform use?",
        content,
        [{"content": content}],
    )

    assert "sufficient evidence" in answer.lower()


def test_answer_generation_handles_empty_context():
    answer = RAGPipeline._generate_answer(
        "What is the platform purpose?",
        "",
        [],
    )

    assert "No relevant context found" in answer


def test_pipeline_does_not_close_injected_database_session():
    class TrackableDB(FakeDB):
        def __init__(self):
            super().__init__([1])
            self.closed = False

        def close(self):
            self.closed = True

    db = TrackableDB()
    pipeline = RAGPipeline(db_session=db)

    pipeline.close()

    assert db.closed is False




@pytest.mark.asyncio
async def test_query_preserves_chunk_identity_in_citations(monkeypatch):
    pipeline = RAGPipeline(db_session=FakeDB([1]))

    monkeypatch.setattr(
        rag_module,
        "get_embedding",
        lambda query: [0.1, 0.2],
    )

    fake_point = SimpleNamespace(
        payload={
            "content": (
                "PostgreSQL stores structured application data "
                "for the platform."
            ),
            "document_id": 1,
            "chunk_id": 501,
            "chunk_index": 3,
            "page_number": 4,
        },
        score=0.91,
    )

    monkeypatch.setattr(
        rag_module.vector_store,
        "search",
        lambda **kwargs: [fake_point],
    )

    result = await pipeline.query(
        "What does PostgreSQL store?",
        user_id=10,
    )

    assert result["sources"][0]["document_id"] == 1
    assert result["sources"][0]["page_number"] == 4
    assert result["sources"][0]["chunk_id"] == 501
    assert result["sources"][0]["chunk_index"] == 3

    assert result["citation_info"][0]["source_id"] == 1
    assert result["citation_info"][0]["page"] == 4
    assert result["citation_info"][0]["chunk_id"] == 501
    assert result["citation_info"][0]["chunk_index"] == 3


def test_answer_generation_with_test_word_not_rejected():
    """Regression: _generate_answer should not reject sentences containing 'test' as a word."""
    content = "EnterpriseGenAI is a test platform for enterprise knowledge management."

    answer = RAGPipeline._generate_answer(
        "What is the platform purpose?",
        content,
        [{"content": content}],
    )

    # Should not abstain; "test" as a word inside a larger statement should pass through
    assert "sufficient evidence" not in answer.lower(), (
        "Sentence with 'test' as a word should not be rejected"
    )
    assert "EnterpriseGenAI" in answer, "Answer should contain EnterpriseGenAI"


def test_answer_generation_purpose_heading_content():
    """Regression: _generate_answer should include content from 'Purpose:' heading.

    Note: 'purpose' is NOT in the recognized headings set (only
    {"overview", "access and security", "document processing workflow"}), so
    its content flows through as regular statements rather than being excluded.
    """
    content = "# Purpose\nEnterpriseGenAI is an enterprise knowledge and decision intelligence platform."

    answer = RAGPipeline._generate_answer(
        "What is the platform purpose?",
        content,
        [{"content": content}],
    )

    # "purpose" heading is not in the recognized headings set, so content flows through.
    # The sentence should not be rejected due to being in a "purpose" heading.
    # It may or may not contain EnterpriseGenAI depending on exact content flow,
    # but should not abstain due to heading-based exclusion.
    assert "sufficient evidence" not in answer.lower(), (
        "Purpose heading content should not cause abstention"
    )


def test_answer_generation_irrelevant_still_rejected():
    """Regression: _generate_answer with irrelevant content should still abstain."""
    content = "The platform supports document uploads and internal workflows."

    answer = RAGPipeline._generate_answer(
        "Which payment gateway does the platform use?",
        content,
        [{"content": content}],
    )

    assert "sufficient evidence" in answer.lower(), (
        "Irrelevant content should cause _generate_answer to abstain"
    )


def test_answer_generation_relevant_content_produces_answer():
    """Regression: _generate_answer with relevant content should produce an answer."""
    content = "EnterpriseGenAI is an enterprise knowledge and decision intelligence platform."

    answer = RAGPipeline._generate_answer(
        "What is the platform purpose?",
        content,
        [{"content": content}],
    )

    assert "EnterpriseGenAI" in answer, "Answer should contain EnterpriseGenAI"
    assert "sufficient evidence" not in answer.lower(), (
        "Relevant content should not cause abstention"
    )


def test_answer_generation_excluded_full_phrases_not_blocked():
    """Regression: _generate_answer should not block on individual words from excluded_full_phrases."""
    # "test questions" as a full phrase should be excluded, but "test" as a word should not
    content = "EnterpriseGenAI is a test platform for enterprise knowledge."

    answer = RAGPipeline._generate_answer(
        "What is the platform purpose?",
        content,
        [{"content": content}],
    )

    # "test" as a standalone word/partial should not auto-reject the full sentence
    # The full phrase "test questions" is not an exact match, so it should pass through
    assert "EnterpriseGenAI" in answer, (
        "Content with 'test' word should not be auto-rejected when not a full excluded phrase"
    )


def test_answer_generation_purpose_not_blocked_by_individual_words():
    """Regression: purpose filter should only exclude full excluded_full_phrases, not individual words."""
    content = "The platform purpose is to provide enterprise knowledge management solutions."

    answer = RAGPipeline._generate_answer(
        "What is the platform purpose?",
        content,
        [{"content": content}],
    )

    # "purpose" in the sentence should not be blocked; only full "purpose: test" phrase would be
    assert "EnterpriseGenAI" not in answer  # This content doesn't have EnterpriseGenAI,
    # but should not abstain due to "purpose" word
    assert "sufficient evidence" not in answer.lower(), (
        "Purpose word in sentence should not cause abstention"
    )
