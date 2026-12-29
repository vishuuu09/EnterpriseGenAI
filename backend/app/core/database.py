"""Database initialization and session management."""

import os

from sqlalchemy import create_engine, MetaData
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base

from app.core.config import settings

# Use DATABASE_URL env var if set, otherwise fall back to settings
# The DATABASE_URL uses psycopg2 dialect (pure Python, no libpq needed)
database_url = os.environ.get("DATABASE_URL", settings.database_url)

# Synchronous metadata for model definitions
metadata = MetaData()

# Synchronous engine for all operations
# Use psycopg2 dialect (pure Python, no libpq dependency needed)
# DATABASE_URL must use postgresql+psycopg2:// driver for sync engine
engine = create_engine(
    str(database_url),
    echo=False,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

# Session maker for synchronous operations
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Declarative base class for model definitions
Base = declarative_base(metadata=metadata)


def get_db():
    """Dependency to get synchronous database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables():
    """Create all database tables synchronously."""
    Base.metadata.create_all(bind=engine)