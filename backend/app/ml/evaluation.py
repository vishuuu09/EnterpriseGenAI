
"""Evaluation pipeline for the EnterpriseGenAI RAG system.

Supports:
- Precision@K, Recall@K and MRR
- Answer relevance
- Context relevance
- Heuristic groundedness
- Unanswerable-question handling
- User-scoped asynchronous RAG evaluation
- Evaluation result persistence

Context relevance and groundedness are heuristic metrics,
not LLM-judged factual entailment.
"""

import hashlib
from datetime import datetime

from sqlalchemy import select
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.models import Evaluation, SystemConfig
from app.rag.pipeline import RAGPipeline


# ============================================================
# DATASET UTILITIES
# ============================================================

def hash_text(text: str) -> str:
    """Generate a deterministic SHA-256 hash."""
    return hashlib.sha256(
        text.lower().strip().encode("utf-8")
    ).hexdigest()


class EvaluationDatasetItem:
    """One evaluation question and its ground truth."""

    def __init__(
        self,
        question: str,
        expected_answer: str | None = None,
        relevant_chunk_ids: list[int] | None = None,
        categories: list[str] | None = None,
        is_unanswerable: bool = False,
    ):
        self.question = question
        self.expected_answer = expected_answer
        self.relevant_chunk_ids = relevant_chunk_ids or []
        self.categories = categories or []
        self.is_unanswerable = is_unanswerable


class EvaluationDataset:
    """A documented dataset for RAG evaluation."""

    def __init__(
        self,
        name: str,
        description: str | None = None,
    ):
        self.name = name
        self.description = description
        self.items: list[EvaluationDatasetItem] = []
        self._item_hashes = set()

    def add(
        self,
        question: str,
        expected_answer: str | None = None,
        relevant_chunk_ids: list[int] | None = None,
        categories: list[str] | None = None,
        is_unanswerable: bool = False,
    ):
        """Add a question, ignoring duplicate questions."""

        item_hash = hash_text(question)

        if item_hash in self._item_hashes:
            return next(
                item for item in self.items
                if hash_text(item.question) == item_hash
            )

        item = EvaluationDatasetItem(
            question=question,
            expected_answer=expected_answer,
            relevant_chunk_ids=relevant_chunk_ids,
            categories=categories,
            is_unanswerable=is_unanswerable,
        )

        self.items.append(item)
        self._item_hashes.add(item_hash)

        return item

    def get_questions(self) -> list[str]:
        return [item.question for item in self.items]

    def get_expected_answers(self) -> list[str | None]:
        return [item.expected_answer for item in self.items]

    def get_is_unanswerable(self) -> list[bool]:
        return [item.is_unanswerable for item in self.items]

    def get_relevant_chunk_ids(self) -> list[list[int]]:
        return [item.relevant_chunk_ids for item in self.items]

    def count(self) -> int:
        return len(self.items)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "created_at": datetime.utcnow().isoformat(),
            "items": [
                {
                    "question": item.question,
                    "expected_answer": item.expected_answer,
                    "relevant_chunk_ids": item.relevant_chunk_ids,
                    "categories": item.categories,
                    "is_unanswerable": item.is_unanswerable,
                }
                for item in self.items
            ],
        }

    @classmethod
    def from_dict(cls, data: dict):
        dataset = cls(
            name=data["name"],
            description=data.get("description"),
        )

        for item_data in data.get("items", []):
            dataset.add(
                question=item_data["question"],
                expected_answer=item_data.get("expected_answer"),
                relevant_chunk_ids=item_data.get(
                    "relevant_chunk_ids", []
                ),
                categories=item_data.get("categories", []),
                is_unanswerable=item_data.get(
                    "is_unanswerable", False
                ),
            )

        return dataset


# ============================================================
# RETRIEVAL METRICS
# ============================================================

def compute_retrieval_metrics(
    search_results_list: list[list[int]],
    relevant_chunk_ids_list: list[list[int]],
    k_values: list[int] | None = None,
) -> dict:
    """Compute Precision@K, Recall@K and MRR.

    Precision@K = relevant retrieved chunks / K

    Recall@K = relevant retrieved chunks / total relevant chunks

    MRR = mean reciprocal rank of the first relevant result.
    """

    if k_values is None:
        k_values = [1, 3, 5, 10]

    if len(search_results_list) != len(relevant_chunk_ids_list):
        raise ValueError(
            "Search results and ground-truth lists must have equal lengths."
        )

    if not k_values or any(
        not isinstance(k, int)
        or isinstance(k, bool)
        or k <= 0
        for k in k_values
    ):
        raise ValueError("All k_values must be positive integers.")

    all_precisions = {
        f"P@{k}": [] for k in k_values
    }

    all_recalls = {
        f"R@{k}": [] for k in k_values
    }

    reciprocal_ranks = []
    per_query = []

    for search_results, relevant_ids in zip(
        search_results_list,
        relevant_chunk_ids_list,
    ):
        relevant_set = set(relevant_ids)
        query_metrics = {}

        for k in k_values:
            top_k_results = search_results[:k]

            relevant_count = len(
                set(top_k_results) & relevant_set
            )

            precision = relevant_count / k

            recall = (
                relevant_count / len(relevant_set)
                if relevant_set
                else 0.0
            )

            query_metrics[f"P@{k}"] = precision
            query_metrics[f"R@{k}"] = recall

            all_precisions[f"P@{k}"].append(precision)
            all_recalls[f"R@{k}"].append(recall)

        first_relevant_rank = next(
            (
                rank
                for rank, chunk_id in enumerate(
                    search_results,
                    start=1,
                )
                if chunk_id in relevant_set
            ),
            None,
        )

        reciprocal_rank = (
            1.0 / first_relevant_rank
            if first_relevant_rank is not None
            else 0.0
        )

        reciprocal_ranks.append(reciprocal_rank)

        per_query.append({
            "retrieved": len(search_results),
            "relevant": len(relevant_set),
            "retrieved_relevant": len(
                set(search_results) & relevant_set
            ),
            "precision_at_k": {
                f"P@{k}": query_metrics[f"P@{k}"]
                for k in k_values
            },
            "recall_at_k": {
                f"R@{k}": query_metrics[f"R@{k}"]
                for k in k_values
            },
            "rr": reciprocal_rank,
        })

    return {
        "precision_at_k": {
            metric: (
                sum(values) / len(values)
                if values else 0.0
            )
            for metric, values in all_precisions.items()
        },
        "recall_at_k": {
            metric: (
                sum(values) / len(values)
                if values else 0.0
            )
            for metric, values in all_recalls.items()
        },
        "mrr": (
            sum(reciprocal_ranks) / len(reciprocal_ranks)
            if reciprocal_ranks
            else 0.0
        ),
        "per_query": per_query,
    }


# ============================================================
# ANSWER RELEVANCE
# ============================================================

def compute_answer_relevance(
    question: str,
    expected_answer: str,
    generated_answer: str,
) -> float:
    """Calculate lexical overlap between expected and generated answers.

    This is a heuristic score, not an LLM evaluation.
    """

    if not generated_answer or not expected_answer:
        return 0.0

    stop_words = {
        "the", "a", "an", "and", "or", "but",
        "is", "are", "was", "were", "in", "on",
        "at", "to", "of", "for", "with", "what",
        "when", "where", "who", "why", "how",
    }

    generated_words = {
        word for word in generated_answer.lower().split()
        if word not in stop_words
    }

    expected_words = {
        word for word in expected_answer.lower().split()
        if word not in stop_words
    }

    if not generated_words or not expected_words:
        return 0.0

    overlap = generated_words & expected_words

    union = generated_words | expected_words

    jaccard = len(overlap) / len(union) if union else 0.0

    question_words = {
        word for word in question.lower().split()
        if word not in stop_words
    }

    question_coverage = (
        len(question_words & expected_words) / len(question_words)
        if question_words
        else 0.0
    )

    score = 0.7 * jaccard + 0.3 * question_coverage

    return round(score, 4)


# ============================================================
# CONTEXT RELEVANCE
# ============================================================

def compute_context_relevance(
    question: str,
    context: str,
    threshold: float = 0.1,
) -> dict:
    """Calculate TF-IDF context relevance and lexical coverage."""

    if not context.strip():
        return {
            "similarity": 0.0,
            "coverage": 0.0,
            "relevant_sentences": 0,
            "total_sentences": 0,
        }

    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            max_features=5000,
        )

        matrix = vectorizer.fit_transform([
            context,
            question,
        ])

        similarity = cosine_similarity(
            matrix[0:1],
            matrix[1:2],
        )[0][0]

    except ValueError:
        similarity = 0.0

    question_words = set(question.lower().split())

    sentences = [
        sentence.strip()
        for sentence in context.split(". ")
        if sentence.strip()
    ]

    relevant_sentences = sum(
        1
        for sentence in sentences
        if question_words & set(sentence.lower().split())
    )

    coverage = (
        relevant_sentences / len(sentences)
        if sentences
        else 0.0
    )

    return {
        "similarity": round(float(similarity), 4),
        "coverage": round(coverage, 4),
        "relevant_sentences": relevant_sentences,
        "total_sentences": len(sentences),
    }


# ============================================================
# GROUNDEDNESS
# ============================================================

def compute_groundedness(
    question: str,
    context: str,
    generated_answer: str,
) -> dict:
    """Estimate groundedness through lexical token overlap.

    This is not a semantic entailment model.
    """

    if not generated_answer.strip() or not context.strip():
        return {
            "grounded": False,
            "supporting_sentences": 0,
            "total_claims": 0,
            "grounded_ratio": 0.0,
        }

    claims = [
        sentence.strip()
        for sentence in generated_answer.split(". ")
        if sentence.strip()
    ]

    if not claims:
        claims = [generated_answer.strip()]

    context_words = set(context.lower().split())

    supporting = 0

    for claim in claims:
        claim_words = set(claim.lower().split())

        if not claim_words:
            supporting += 1
            continue

        overlap_ratio = (
            len(claim_words & context_words) / len(claim_words)
        )

        if overlap_ratio > 0.5:
            supporting += 1

    total_claims = len(claims)

    grounded_ratio = (
        supporting / total_claims
        if total_claims
        else 0.0
    )

    return {
        "grounded": grounded_ratio >= 0.5,
        "supporting_sentences": supporting,
        "total_claims": total_claims,
        "grounded_ratio": round(grounded_ratio, 4),
    }


# ============================================================
# INPUT VALIDATION
# ============================================================

def _validate_evaluation_inputs(
    pipeline: RAGPipeline,
    dataset: EvaluationDataset,
    user_id: int,
    top_k: int,
):
    if user_id is None:
        raise ValueError("Authenticated user ID is required.")

    if not isinstance(user_id, int) or isinstance(user_id, bool):
        raise ValueError("user_id must be an integer.")

    if top_k <= 0:
        raise ValueError("top_k must be positive.")

    if not dataset.items:
        raise ValueError("Evaluation dataset is empty.")

    if any(
        not isinstance(item.question, str)
        or not item.question.strip()
        for item in dataset.items
    ):
        raise ValueError(
            "Evaluation dataset contains an empty or invalid question."
        )

    if not hasattr(pipeline, "top_k"):
        raise ValueError(
            "RAG pipeline does not expose a top_k configuration."
        )


# ============================================================
# RETRIEVAL EVALUATION
# ============================================================

async def evaluate_retrieval(
    pipeline: RAGPipeline,
    dataset: EvaluationDataset,
    user_id: int,
    top_k: int = 5,
) -> dict:
    """Evaluate retrieval using authenticated user-scoped RAG."""

    _validate_evaluation_inputs(
        pipeline,
        dataset,
        user_id,
        top_k,
    )

    questions = dataset.get_questions()

    relevant_chunk_ids_list = (
        dataset.get_relevant_chunk_ids()
    )

    search_results_list = []

    original_top_k = pipeline.top_k

    try:
        pipeline.top_k = top_k

        for question in questions:
            response = await pipeline.query(
                question,
                user_id=user_id,
            )

            sources = response.get("sources", [])

            retrieved_ids = [
                source["chunk_id"]
                for source in sources
                if source.get("chunk_id") is not None
            ]

            search_results_list.append(
                retrieved_ids[:top_k]
            )

    finally:
        pipeline.top_k = original_top_k

    k_values = sorted(set([1, 3, top_k]))

    metrics = compute_retrieval_metrics(
        search_results_list,
        relevant_chunk_ids_list,
        k_values=k_values,
    )

    metrics.update({
        "dataset_name": dataset.name,
        "questions_evaluated": len(questions),
        "k_value": top_k,
        "failed_queries": 0,
    })

    return metrics


# ============================================================
# ANSWER QUALITY EVALUATION
# ============================================================

async def evaluate_answers(
    pipeline: RAGPipeline,
    dataset: EvaluationDataset,
    user_id: int,
    top_k: int = 5,
) -> dict:
    """Evaluate answer relevance, context relevance and groundedness."""

    _validate_evaluation_inputs(
        pipeline,
        dataset,
        user_id,
        top_k,
    )

    questions = dataset.get_questions()
    expected_answers = dataset.get_expected_answers()
    is_unanswerable = dataset.get_is_unanswerable()

    answer_relevances = []
    context_relevances = []
    groundedness_results = []

    no_evidence_count = 0
    unanswerable_handled_correctly = 0

    original_top_k = pipeline.top_k

    try:
        pipeline.top_k = top_k

        for index, question in enumerate(questions):
            response = await pipeline.query(
                question,
                user_id=user_id,
            )

            generated_answer = response.get("answer", "")
            context = response.get("context", "")

            evidence_found = response.get(
                "retrieval_metadata", {}
            ).get("evidence_found")

            if evidence_found is False:
                no_evidence_count += 1

                if is_unanswerable[index]:
                    unanswerable_handled_correctly += 1

                answer_relevances.append(None)

                context_relevances.append({
                    "similarity": 0.0,
                    "coverage": 0.0,
                    "relevant_sentences": 0,
                    "total_sentences": 0,
                })

                groundedness_results.append({
                    "grounded": False,
                    "supporting_sentences": 0,
                    "total_claims": 0,
                    "grounded_ratio": 0.0,
                })

                continue

            expected = expected_answers[index]

            if expected is not None:
                answer_relevances.append(
                    compute_answer_relevance(
                        question,
                        expected,
                        generated_answer,
                    )
                )
            else:
                answer_relevances.append(None)

            context_relevances.append(
                compute_context_relevance(
                    question,
                    context,
                )
            )

            groundedness_results.append(
                compute_groundedness(
                    question,
                    context,
                    generated_answer,
                )
            )

    finally:
        pipeline.top_k = original_top_k

    valid_answer_relevances = [
        value
        for value in answer_relevances
        if value is not None
    ]

    average_answer_relevance = (
        round(
            sum(valid_answer_relevances)
            / len(valid_answer_relevances),
            4,
        )
        if valid_answer_relevances
        else None
    )

    valid_context_scores = [
        item["similarity"]
        for item in context_relevances
        if item["similarity"] > 0
    ]

    average_context_similarity = (
        round(
            sum(valid_context_scores)
            / len(valid_context_scores),
            4,
        )
        if valid_context_scores
        else None
    )

    valid_groundedness = [
        item["grounded"]
        for item in groundedness_results
        if item["total_claims"] > 0
    ]

    groundedness_rate = (
        round(
            sum(valid_groundedness)
            / len(valid_groundedness),
            4,
        )
        if valid_groundedness
        else None
    )

    no_evidence_rate = round(
        no_evidence_count / len(questions),
        4,
    )

    unanswerable_count = sum(is_unanswerable)

    unanswerable_rate = (
        round(
            unanswerable_handled_correctly
            / unanswerable_count,
            4,
        )
        if unanswerable_count
        else None
    )

    return {
        "answer_relevance": {
            "average": average_answer_relevance,
            "per_question": answer_relevances,
            "n_valid": len(valid_answer_relevances),
            "no_evidence_count": no_evidence_count,
            "no_evidence_rate": no_evidence_rate,
        },
        "context_relevance": {
            "average_similarity": average_context_similarity,
            "per_question": context_relevances,
        },
        "groundedness": {
            "groundedness_rate": groundedness_rate,
            "per_question": groundedness_results,
        },
        "unanswerable_handling": {
            "correctly_handled": unanswerable_handled_correctly,
            "total_unanswerable": unanswerable_count,
            "rate": unanswerable_rate,
        },
    }


# ============================================================
# COMPLETE EVALUATION
# ============================================================

async def run_evaluation(
    pipeline: RAGPipeline,
    dataset: EvaluationDataset,
    user_id: int,
    top_k: int = 5,
    include_retrieval: bool = True,
    include_answer_quality: bool = True,
) -> dict:
    """Run the complete asynchronous RAG evaluation."""

    if not include_retrieval and not include_answer_quality:
        raise ValueError(
            "At least one evaluation category must be enabled."
        )

    _validate_evaluation_inputs(
        pipeline,
        dataset,
        user_id,
        top_k,
    )

    timestamp = datetime.utcnow().isoformat()

    config = {
        "top_k": top_k,
        "include_retrieval": include_retrieval,
        "include_answer_quality": include_answer_quality,
        "dataset_name": dataset.name,
        "questions_evaluated": dataset.count(),
        "user_id": user_id,
        "timestamp": timestamp,
    }

    results = {
        "config": config,
        "timestamp": timestamp,
        "dataset_name": dataset.name,
    }

    if include_retrieval:
        results["retrieval_metrics"] = (
            await evaluate_retrieval(
                pipeline,
                dataset,
                user_id=user_id,
                top_k=top_k,
            )
        )

    if include_answer_quality:
        results["answer_quality"] = (
            await evaluate_answers(
                pipeline,
                dataset,
                user_id=user_id,
                top_k=top_k,
            )
        )

    return results


# ============================================================
# DATABASE PERSISTENCE
# ============================================================

def save_evaluation_results(
    results: dict,
    db_session,
    evaluation_name: str,
    created_by_user_id: int,
) -> Evaluation:
    """Save evaluation results and summary to the database."""

    if created_by_user_id is None:
        raise ValueError("Evaluation owner ID is required.")

    config = results.get("config", {})

    retrieval = results.get("retrieval_metrics", {})
    answer_quality = results.get("answer_quality", {})

    summary = {
        "config": config,
        "retrieval_summary": {},
        "answer_quality_summary": {},
    }

    if retrieval:
        summary["retrieval_summary"] = {
            "mrr": retrieval.get("mrr"),
            "avg_precision": retrieval.get(
                "precision_at_k", {}
            ),
            "avg_recall": retrieval.get(
                "recall_at_k", {}
            ),
            "questions_evaluated": retrieval.get(
                "questions_evaluated"
            ),
            "k_value": retrieval.get("k_value"),
        }

    if answer_quality:
        relevance = answer_quality.get(
            "answer_relevance", {}
        )

        groundedness = answer_quality.get(
            "groundedness", {}
        )

        context = answer_quality.get(
            "context_relevance", {}
        )

        unanswerable = answer_quality.get(
            "unanswerable_handling", {}
        )

        summary["answer_quality_summary"] = {
            "avg_answer_relevance": relevance.get(
                "average"
            ),
            "groundedness_rate": groundedness.get(
                "groundedness_rate"
            ),
            "context_avg_similarity": context.get(
                "average_similarity"
            ),
            "no_evidence_rate": relevance.get(
                "no_evidence_rate"
            ),
            "unanswerable_correctly_handled": (
                unanswerable.get("correctly_handled")
            ),
            "total_unanswerable": (
                unanswerable.get("total_unanswerable")
            ),
        }

    timestamp = results.get("timestamp")

    eval_record = Evaluation(
        name=evaluation_name,
        description=(
            f"RAG evaluation: "
            f"{results.get('dataset_name', 'unknown')}"
        ),
        created_by=created_by_user_id,
        status="completed",
        created_at=(
            datetime.fromisoformat(timestamp)
            if timestamp
            else datetime.utcnow()
        ),
        completed_at=datetime.utcnow(),
        questions_count=config.get(
            "questions_evaluated", 0
        ),
        results=summary,
    )

    try:
        db_session.add(eval_record)
        db_session.commit()
        db_session.refresh(eval_record)

    except Exception:
        db_session.rollback()
        raise

    return eval_record


def get_recent_evaluations(
    db_session,
    limit: int = 10,
) -> list[Evaluation]:
    """Retrieve recent evaluation records."""

    if limit <= 0:
        raise ValueError("limit must be positive.")

    statement = (
        select(Evaluation)
        .order_by(Evaluation.created_at.desc())
        .limit(limit)
    )

    result = db_session.execute(statement)

    return result.scalars().all()


def load_dataset_from_db(
    db_session,
) -> EvaluationDataset | None:
    """Load a saved dataset from evaluation results.

    Older evaluation summaries do not necessarily contain dataset items.
    """

    statement = (
        select(SystemConfig)
        .where(SystemConfig.key == "eval_dataset_name")
    )

    config = db_session.execute(
        statement
    ).scalar_one_or_none()

    if not config or not config.value:
        return None

    statement = (
        select(Evaluation)
        .where(Evaluation.name == config.value)
        .order_by(Evaluation.created_at.desc())
    )

    records = db_session.execute(
        statement
    ).scalars().all()

    for record in records:
        if not record.results:
            continue

        dataset_data = record.results.get("dataset")

        if dataset_data and dataset_data.get("items"):
            return EvaluationDataset.from_dict(
                dataset_data
            )

    return None


# ============================================================
# DEFAULT DEMONSTRATION DATASET
# ============================================================

def get_default_enterprise_dataset() -> EvaluationDataset:
    """Create the built-in demonstration evaluation dataset.

    IMPORTANT:
    The chunk IDs and expected answers below are illustrative.
    They must be matched against actual document chunks before
    using retrieval metrics as evidence of real system quality.
    """

    dataset = EvaluationDataset(
        name="enterprise_documents_v1",
        description=(
            "Demonstration enterprise RAG evaluation dataset. "
            "Its example ground-truth chunk IDs are not verified "
            "against the user's actual documents."
        ),
    )

    dataset.add(
        question=(
            "What is the company's revenue growth strategy "
            "mentioned in the documents?"
        ),
        expected_answer=(
            "The company's revenue growth strategy includes "
            "new product launches and market expansion strategies."
        ),
        relevant_chunk_ids=[1, 2, 5],
        categories=["finance", "strategy"],
    )

    dataset.add(
        question=(
            "When was the company's latest product launch "
            "mentioned in the documents?"
        ),
        expected_answer=(
            "The documents mention a new product launch this quarter."
        ),
        relevant_chunk_ids=[1, 3],
        categories=["finance", "products"],
    )

    dataset.add(
        question=(
            "What are the compliance requirements mentioned "
            "in the documents?"
        ),
        expected_answer=(
            "Regulatory requirements must be met for approval, "
            "including compliance checks for new regulations."
        ),
        relevant_chunk_ids=[2, 4],
        categories=["legal", "compliance"],
    )

    dataset.add(
        question="Who is Alice and what is her category?",
        expected_answer="Alice is in the technology category.",
        relevant_chunk_ids=[6],
        categories=["data", "csv"],
    )

    dataset.add(
        question="What is the capital of Mars?",
        expected_answer=None,
        relevant_chunk_ids=[],
        categories=["general", "trivia"],
        is_unanswerable=True,
    )

    dataset.add(
        question="What was the company's revenue in FY2023?",
        expected_answer=None,
        relevant_chunk_ids=[],
        categories=["finance"],
        is_unanswerable=True,
    )

    dataset.add(
        question="Who is the CEO of the company?",
        expected_answer=None,
        relevant_chunk_ids=[],
        categories=["leadership"],
        is_unanswerable=True,
    )

    dataset.add(
        question=(
            "According to the documents, "
            "what are the main risks identified?"
        ),
        expected_answer=(
            "The main risks identified include compliance risks, "
            "litigation risk, and regulatory requirements."
        ),
        relevant_chunk_ids=[2, 4],
        categories=["legal", "risks"],
    )

    dataset.add(
        question=(
            "Compare the marketing approaches mentioned "
            "in the documents."
        ),
        expected_answer=(
            "The documents mention promotional campaigns across "
            "multiple channels, social media, advertising budgets, "
            "and SEO optimization."
        ),
        relevant_chunk_ids=[2, 5],
        categories=["marketing"],
    )

    dataset.add(
        question="What documentation processes are described in the files?",
        expected_answer=(
            "The documents describe PDF and text extraction, "
            "chunking with page-level metadata, embedding generation, "
            "and vector storage in Qdrant."
        ),
        relevant_chunk_ids=[1, 3, 6],
        categories=["ingestion", "pipeline"],
    )

    dataset.add(
        question="What is the company's marketing budget for the upcoming year?",
        expected_answer=(
            "The marketing budget allocation is $500,000 "
            "for digital campaigns and $200,000 for traditional advertising."
        ),
        relevant_chunk_ids=[2, 5],
        categories=["marketing", "finance"],
    )

    dataset.add(
        question="Describe the regulatory environment affecting the company's industry.",
        expected_answer=(
            "The documents mention GDPR, HIPAA, and industry-specific "
            "compliance requirements."
        ),
        relevant_chunk_ids=[2, 4],
        categories=["legal", "compliance"],
    )

    dataset.add(
        question="What are the customer onboarding steps mentioned in the documents?",
        expected_answer=(
            "Customer onboarding involves account setup, training "
            "sessions, and a 30-day ramp-up period with dedicated support."
        ),
        relevant_chunk_ids=[1, 3],
        categories=["ingestion", "pipeline"],
    )

    dataset.add(
        question="Is the company's new product launch compliant with industry standards?",
        expected_answer=(
            "The product launch meets the regulatory compliance "
            "requirements described in the documents."
        ),
        relevant_chunk_ids=[3, 4],
        categories=["legal", "products"],
    )

    dataset.add(
        question="What is the company's projected market share in 2025?",
        expected_answer=None,
        relevant_chunk_ids=[],
        categories=["finance", "forecasting"],
        is_unanswerable=True,
    )

    dataset.add(
        question="Who will be the CFO in 2026?",
        expected_answer=None,
        relevant_chunk_ids=[],
        categories=["leadership", "forecasting"],
        is_unanswerable=True,
    )

    dataset.add(
        question="dsafhksdfh kjsdhf kjsdhf kjsdhf",
        expected_answer=(
            "No relevant information found in the documents."
        ),
        relevant_chunk_ids=[],
        categories=["edge", "nonsense"],
        is_unanswerable=True,
    )

    dataset.add(
        question="What is the company's stock symbol?",
        expected_answer=None,
        relevant_chunk_ids=[],
        categories=["finance"],
        is_unanswerable=True,
    )

    dataset.add(
        question="What was the revenue growth last quarter?",
        expected_answer=None,
        relevant_chunk_ids=[],
        categories=["finance"],
        is_unanswerable=True,
    )

    return dataset


# ============================================================
# DEFAULT EVALUATION RUNNER
# ============================================================

async def run_default_evaluation(
    pipeline: RAGPipeline,
    db_session,
    user_id: int,
    top_k: int = 5,
) -> tuple[dict, Evaluation]:
    """Run the demonstration dataset for a specific user.

    The built-in dataset is illustrative. Verify its ground-truth
    chunk IDs before treating retrieval scores as meaningful.
    """

    if user_id is None:
        raise ValueError("Authenticated user ID is required.")

    dataset = get_default_enterprise_dataset()

    results = await run_evaluation(
        pipeline=pipeline,
        dataset=dataset,
        user_id=user_id,
        top_k=top_k,
    )

    # Include dataset ground truth so it can be reconstructed later.
    results["dataset"] = dataset.to_dict()

    eval_record = save_evaluation_results(
        results=results,
        db_session=db_session,
        evaluation_name=dataset.name,
        created_by_user_id=user_id,
    )

    return results, eval_record
