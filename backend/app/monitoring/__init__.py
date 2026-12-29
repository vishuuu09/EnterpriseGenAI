"""Monitoring and observability module for EnterpriseGenAI."""

import logging
import time
from collections.abc import Callable
from functools import wraps
from typing import Any, Dict, Optional

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Enum,
    Gauge,
    Histogram,
    generate_latest,
)

from app.core.config import settings

logger = logging.getLogger(__name__)


# ===== Prometheus Metrics Registry =====
registry = CollectorRegistry()

# ===== Request Metrics =====

# Request counter
request_count = Counter(
    "enterprisegenai_requests_total",
    "Total number of API requests",
    ["method", "endpoint", "status", "user_role"],
    registry=registry,
)

# Request latency histogram
request_latency = Histogram(
    "enterprisegenai_request_latency_seconds",
    "Request latency in seconds",
    ["method", "endpoint"],
    registry=registry,
)

# Error counter
error_count = Counter(
    "enterprisegenai_errors_total",
    "Total number of errors",
    ["method", "endpoint", "error_type"],
    registry=registry,
)

# ===== Document Processing Metrics =====

# Document upload counter
doc_uploads_total = Counter(
    "enterprisegenai_doc_uploads_total",
    "Total number of document uploads",
    ["file_type", "status"],
    registry=registry,
)

# Document processing status gauge
doc_processing_status = Gauge(
    "enterprisegenai_documents_processing",
    "Number of documents currently being processed",
    ["status"],
    registry=registry,
)

# ===== RAG Metrics =====

# RAG queries total
rag_queries_total = Counter(
    "enterprisegenai_rag_queries_total",
    "Total number of RAG queries executed",
    ["result_type"],
    registry=registry,
)

# RAG retrieval latency
rag_retrieval_latency = Histogram(
    "enterprisegenai_rag_retrieval_latency_seconds",
    "RAG retrieval latency in seconds",
    ["query_type"],
    registry=registry,
)

# ===== LLM Metrics =====

# LLM execution counter
llm_executions_total = Counter(
    "enterprisegenai_llm_executions_total",
    "Total number of LLM executions",
    ["provider", "model", "status"],
    registry=registry,
)

# LLM latency histogram
llm_latency = Histogram(
    "enterprisegenai_llm_latency_seconds",
    "LLM execution latency in seconds",
    ["provider", "model"],
    registry=registry,
)

# ===== Classification Metrics =====

# Classification executions
classification_executions_total = Counter(
    "enterprisegenai_classification_executions_total",
    "Total number of classification executions",
    ["model_version", "status"],
    registry=registry,
)

# ===== Approval Metrics =====

# Approval requests total
approval_requests_total = Counter(
    "enterprisegenai_approval_requests_total",
    "Total number of approval requests",
    ["action_type", "status"],
    registry=registry,
)

# ===== System Metrics =====

# Active users gauge
active_users = Gauge(
    "enterprisegenai_active_users",
    "Number of active users",
    registry=registry,
)

# Uptime gauge
start_time = time.time()

uptime_gauge = Gauge(
    "enterprisegenai_uptime_seconds",
    "Application uptime in seconds",
    registry=registry,
)


def track_request(method: str, endpoint: str):
    """Decorator to track request metrics."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start = time.time()
            user_role = "anonymous"

            try:
                result = await func(*args, **kwargs)
                status = "200"
                return result
            except Exception as e:
                status = str(e.status_code) if hasattr(e, 'status_code') else "500"
                error_type = type(e).__name__
                error_count.labels(method=method, endpoint=endpoint, error_type=error_type).inc()
                raise
            finally:
                duration = time.time() - start
                request_latency.labels(method=method, endpoint=endpoint).observe(duration)
                user_role = getattr(wrapper, '_user_role', 'anonymous')
                request_count.labels(method=method, endpoint=endpoint, status=status, user_role=user_role).inc()

        return wrapper


def track_rag_query(query_type: str = "general"):
    """Decorator to track RAG query metrics."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start = time.time()
            try:
                result = await func(*args, **kwargs)
                result_type = "success"
                return result
            except Exception:
                result_type = "error"
                raise
            finally:
                duration = time.time() - start
                rag_retrieval_latency.labels(query_type=query_type).observe(duration)
                rag_queries_total.labels(result_type=result_type).inc()

        return wrapper


def track_llm_execution(provider: str, model: str):
    """Decorator to track LLM execution metrics."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start = time.time()
            try:
                result = await func(*args, **kwargs)
                status = "success"
                return result
            except Exception:
                status = "error"
                raise
            finally:
                duration = time.time() - start
                llm_latency.labels(provider=provider, model=model).observe(duration)
                llm_executions_total.labels(
                    provider=provider, model=model, status=status
                ).inc()

        return wrapper


def track_classification(execution_status: str = "completed"):
    """Decorator to track classification metrics."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                result = await func(*args, **kwargs)
                return result
            except Exception:
                # Track failed classification
                classification_executions_total.labels(
                    model_version=getattr(wrapper, '_model_version', 'unknown'),
                    status="failed",
                ).inc()
                raise
            finally:
                classification_executions_total.labels(
                    model_version=getattr(wrapper, '_model_version', 'unknown'),
                    status=execution_status,
                ).inc()

        return wrapper


def get_prometheus_metrics():
    """Generate Prometheus metrics output."""
    return generate_latest(registry).decode("utf-8")