
"""Main entry point for EnterpriseGenAI."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_router
from app.core.database import create_tables
from app.core.config import check_production_credentials


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    check_production_credentials()
    print("Starting EnterpriseGenAI backend...")
    create_tables()
    yield
    print("Shutting down EnterpriseGenAI backend...")


app = FastAPI(
    title="EnterpriseGenAI API",
    version="1.0.0",
    description="Enterprise Knowledge & Decision Intelligence Platform",
    lifespan=lifespan,
)

# Allow Docker and Vite local frontends to communicate with the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/")
async def root():
    return {"message": "EnterpriseGenAI API is running", "version": "1.0.0"}


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "enterprisegenai-api"}
