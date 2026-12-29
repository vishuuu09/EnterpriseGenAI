"""Evaluation pipeline for retrieval and answer quality metrics."""

import asyncio
import json
import logging
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.models import Chunk, Document, Embedding, Evaluation
from app.rag.pipeline import RAGPipeline, RAGResponse, SearchResult, VectorStore

logger = logging.getLogger(__name__)

# Ensure tables exist
Base.metadata.create_all(bind=engine)


class EvaluationMetrics:
    """Compute retrieval and answer quality metrics."""

    @staticmethod
    def precision_at_k(retrieved: list[dict], relevant: list[int], k: int) -> float:
        """Compute Precision@K.

        Args:
            retrieved: List of retrieved results with document IDs
            relevant: List of relevant document IDs
            k: Cutoff rank

        Returns:
            Precision@K score
        """
        retrieved_k = retrieved[:k]
        if not retrieved_k:
            return 0.0

        relevant_set = set(relevant)
        retrieved_ids = set()

        for item in retrieved_k:
            doc_id = item.get("document_id") or item.get("id")
            if doc_id is not None:
                retrieved_ids.add(doc_id)

        if not retrieved_ids:
            return 0.0

        relevant_retrieved = retrieved_ids & relevant_set
        return len(relevant_retrieved) / len(retrieved_k)

    @staticmethod
    def recall_at_k(retrieved: list[dict], relevant: list[int], k: int) -> float:
        """Compute Recall@K.

        Args:
            retrieved: List of retrieved results with document IDs
            relevant: List of relevant document IDs
            k: Cutoff rank

        Returns:
            Recall@K score
        """
        retrieved_k = retrieved[:k]
        if not relevant:
            return 0.0

        relevant_set = set(relevant)
        retrieved_ids = set()

        for item in retrieved_k:
            doc_id = item.get("document_id") or item.get("id")
            if doc_id is not None:
                retrieved_ids.add(doc_id)

        relevant_retrieved = retrieved_ids & relevant_set
        return len(relevant_retrieved) / len(relevant_set)

    @staticmethod
    def mean_reciprocal_rank(retrieved: list[dict], relevant: list[int]) -> float:
        """Compute Mean Reciprocal Rank (MRR).

        Args:
            retrieved: List of retrieved results ranked by relevance
            relevant: List of relevant document IDs

        Returns:
            MRR score
        """
        relevant_set = set(relevant)

        for i, item in enumerate(retrieved):
            doc_id = item.get("document_id") or item.get("id")
            if doc_id in relevant_set:
                return 1.0 / (i + 1)

        # No relevant document found
        return 0.0

    @staticmethod
    def calculate_metrics(
        retrieval_results: dict,
        ground_truth: dict,
        k_values: list[int] = None
    ) -> dict[str, Any]:
        """Calculate comprehensive retrieval metrics.

        Args:
            retrieval_results: Results from RAG query
            ground_truth: Ground truth information with relevant doc IDs
            k_values: List of K values to compute metrics at

        Returns:
            Dictionary of metrics
        """
        if k_values is None:
            k_values = [1, 3, 5, 10]

        retrieved = retrieval_results.get("sources", [])
        relevant_docs = ground_truth.get("relevant_document_ids", [])

        metrics = {}

        for k in k_values:
            metrics[f"precision_at_{k}"] = EvaluationMetrics.precision_at_k(
                retrieved, relevant_docs, k
            )
            metrics[f"recall_at_{k}"] = EvaluationMetrics.recall_at_k(
                retrieved, relevant_docs, k
            )

        metrics["mrr"] = EvaluationMetrics.mean_reciprocal_rank(retrieved, relevant_docs)

        # Calculate average similarity
        if retrieved:
            sim_scores = [s.get("similarity_score", 0) for s in retrieved]
            metrics["avg_similarity"] = float(np.mean(sim_scores))
            metrics["max_similarity"] = float(max(sim_scores))
            metrics["min_similarity"] = float(min(sim_scores))
        else:
            metrics["avg_similarity"] = 0.0
            metrics["max_similarity"] = 0.0
            metrics["min_similarity"] = 0.0

        # Retrieval latency
        retrieval_metadata = retrieval_results.get("retrieval_metadata", {})
        metrics["retrieval_latency"] = retrieval_metadata.get("latency", 0.0)

        return metrics


class AnswerEvaluation:
    """Evaluate answer quality metrics."""

    @staticmethod
    def evaluate_relevance(query: str, answer: str, context: str) -> float:
        """Evaluate relevance of answer to query.

        Uses simple keyword overlap as a basic metric.
        """
        query_words = set(query.lower().split())
        answer_words = set(answer.lower().split())
        context_words = set(context.lower().split())

        if not query_words:
            return 0.0

        # proportion of query words found in answer
        answer_overlap = len(query_words & answer_words) / len(query_words)

        # proportion of query words found in context
        context_overlap = len(query_words & context_words) / len(query_words)

        # weighted: answers should be grounded in context
        relevance = 0.7 * answer_overlap + 0.3 * context_overlap

        return min(relevance, 1.0)

    @staticmethod
    def evaluate_faithfulness(context: str, answer: str) -> float:
        """Evaluate faithfulness/groundedness of answer to context.

        Checks if answer claims are supported by context.
        """
        # Simple implementation: check if answer sentences have high overlap with context
        answer_sentences = [s.strip() for s in answer.split('.') if s.strip()]
        context_sentences = [s.strip() for s in context.split('.') if s.strip()]

        if not answer_sentences or not context_sentences:
            return 0.5  # neutral score

        faithfulness_scores = []
        for sent in answer_sentences:
            # Check if sentence words are in context
            sent_words = set(sent.lower().split())
            context_words = set(' '.join(context_sentences).lower().split())

            # proportion of answer sentence words found in context
            if context_words:
                overlap = len(sent_words & context_words) / len(sent_words)
                faithfulness_scores.append(overlap)
            else:
                faithfulness_scores.append(0.0)

        if faithfulness_scores:
            return float(np.mean(faithfulness_scores))
        return 0.5

    @staticmethod
    def evaluate_citation_correctness(
        citation_info: list[dict],
        actual_sources: list[dict]
    ) -> float:
        """Evaluate if citations correctly match the sources.

        Compares cited document IDs and pages with actual source documents.
        """
        if not citation_info or not actual_sources:
            return 0.0

        correct = 0
        total = min(len(citation_info), len(actual_sources))

        for i in range(total):
            cited = citation_info[i]
            actual = actual_sources[i] if i < len(actual_sources) else {}

            cited_doc = cited.get("source_id")
            actual_doc = actual.get("document_id")

            cited_page = cited.get("page")
            actual_page = actual.get("page")

            if cited_doc == actual_doc and cited_page == actual_page:
                correct += 1

        return correct / total if total > 0 else 0.0

    @staticmethod
    def evaluate_completeness(
        query: str, answer: str, context: str,
        ground_truth_answer: str = None
    ) -> dict[str, float]:
        """Evaluate answer completeness.

        Checks if the answer covers key information from the query.
        """
        query_words = set(query.lower().split())
        answer_words = set(answer.lower().split())

        if not query_words:
            return {"coverage": 0.0, "missing_key_info": 0}

        # How many query concepts are covered in answer
        covered = len(query_words & answer_words)
        total = len(query_words)
        coverage = covered / total if total > 0 else 0.0

        # Identify missing key information
        missing = total - covered

        return {
            "coverage": round(coverage, 4),
            "missing_key_info": missing,
            "total_query_concepts": total,
        }


def run_evaluation_dataset(
    evaluation_name: str,
    questions: list[str],
    ground_truth: dict[str, dict],
    db: Session = None
) -> dict[str, Any]:
    """Run evaluation on a dataset of questions.

    Args:
        evaluation_name: Name of the evaluation run
        questions: List of question strings
        ground_truth: Dict mapping questions to {relevant_docs, reference_answer}
        db: Database session

    Returns:
        Evaluation report with metrics
    """
    if db is None:
        db = SessionLocal()

    rag_pipeline = RAGPipeline(db)
    metrics_accumulator = defaultdict(list)

    for question in questions:
        try:
            # Get ground truth for this question
            gt = ground_truth.get(question, {})
            relevant_docs = gt.get("relevant_document_ids", [])
            reference_answer = gt.get("reference_answer", "")

            # Execute RAG query
            result = asyncio.get_event_loop().run_until_complete(
                rag_pipeline.query(question)
            )

            # Compute metrics
            # Relevance
            relevance = AnswerEvaluation.evaluate_relevance(
                question, result.get("answer", ""), result.get("context", "")
            )
            metrics_accumulator["relevance"].append(relevance)

            # Faithfulness
            faithfulness = AnswerEvaluation.evaluate_faithfulness(
                result.get("context", ""), result.get("answer", "")
            )
            metrics_accumulator["faithfulness"].append(faithfulness)

            # Citation correctness
            citation_info = result.get("citation_info", [])
            # For simplicity, use the sources from the result
            actual_sources = [{"document_id": s.get("document_id"), "page": s.get("page_number")}
                            for s in citation_info]
            citation_correctness = AnswerEvaluation.evaluate_citation_correctness(
                citation_info, [{"document_id": d, "page": None} for d in relevant_docs]
            )
            metrics_accumulator["citation_correctness"].append(citation_correctness)

            # Completeness
            completeness = AnswerEvaluation.evaluate_completeness(
                question, result.get("answer", ""), result.get("context", ""),
                reference_answer
            )
            metrics_accumulator["completeness_coverage"].append(completeness["coverage"])
            metrics_accumulator["completeness_missing"].append(completeness["missing_key_info"])

        except Exception as e:
            logger.error(f"Error evaluating question: {question}: {e}")
            continue

    # Compute aggregate metrics
    report = {
        "evaluation_name": evaluation_name,
        "timestamp": datetime.utcnow().isoformat(),
        "total_questions": len(questions),
        "questions_evaluated": len(metrics_accumulator["relevance"]),
        "metrics": {},
    }

    # Average metrics
    for metric_name, values in metrics_accumulator.items():
        if values:
            report["metrics"][metric_name] = {
                "mean": float(np.mean(values)),
                "min": float(min(values)),
                "max": float(max(values)),
                "count": len(values),
            }

    # Add limitations note
    report["limitations"] = (
        "Note: Metrics based on keyword overlap and simple heuristics. "
        "Faithfulness evaluates groundedness but does not guarantee absence of hallucinations. "
        "Citation correctness depends on vector search accuracy and document indexing quality. "
        "Lexical overlap metrics may not correlate with factual accuracy."
    )

    # Save evaluation to database
    try:
        from app.models import Evaluation as EvaluationModel
        eval_rec = EvaluationModel(
            name=evaluation_name,
            description=f"Evaluation of {len(questions)} questions",
            created_by=1,
            status="completed",
            questions_count=len(questions),
            results=report,
        )
        db.add(eval_rec)
        db.commit()
        logger.info(f"Evaluation {evaluation_name} saved to database")
    except Exception as e:
        logger.warning(f"Could not save evaluation: {e}")

    return report