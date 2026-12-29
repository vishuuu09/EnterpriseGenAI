FROM python:3.12-slim AS builder

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Core packages (fastapi, sqlalchemy, langchain, etc.)
RUN uv pip install --system --no-cache \
    fastapi uvicorn[standard] sqlalchemy[asyncio] alembic pydantic pydantic-settings \
    langchain qdrant-client fastembed faiss-cpu scikit-learn numpy pandas \
    python-multipart python-jose[cryptography] passlib[bcrypt] python-dotenv \
    httpx ruff prometheus-client greenlet psycopg2-binary python-docx>=1.5.0 \
    PyPDF2 asyncpg

# Application stage

FROM python:3.12-slim

# Create app user
RUN useradd -m appuser

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
COPY pyproject.toml .
RUN uv pip install --system --no-cache -e ".[dev]"
COPY app /app/app

# Set environment
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Expose port
EXPOSE 8000

# Run as non-root user
USER appuser

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]