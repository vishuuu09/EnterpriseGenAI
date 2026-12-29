"""Main entry point for the EnterpriseGenAI backend application."""

from contextlib import asynccontextmanager

from app.api.v1.api_router import api_router
from app.core.database import create_tables
from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup: create database tables
    print("🚀 Starting EnterpriseGenAI backend...")
    await create_tables()
    yield
    # Shutdown: cleanup
    print("🛑 Shutting down EnterpriseGenAI backend...")


app = FastAPI(
    title="EnterpriseGenAI API",
    version="1.0.0",
    description="Enterprise Knowledge & Decision Intelligence Platform",
    lifespan=lifespan,
)

# Include API router
app.include_router(api_router, prefix="/api/v1")


@app.get("/")
async def root():
    """Root endpoint."""
    return {"message": "EnterpriseGenAI API is running", "version": "1.0.0"}


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "enterprisegenai-api"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )