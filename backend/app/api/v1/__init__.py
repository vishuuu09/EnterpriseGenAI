"""API v1 package - exposes the api_router for inclusion in the FastAPI app."""
from .router import router

api_router = router