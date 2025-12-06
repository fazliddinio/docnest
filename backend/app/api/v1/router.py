"""API v1 router configuration."""

from fastapi import APIRouter

from app.api.v1 import auth, documents, events, health, organizations, search

router = APIRouter()

router.include_router(health.router, tags=["Health"])
router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
router.include_router(organizations.router, prefix="/organizations", tags=["Organizations"])
router.include_router(documents.router, tags=["Documents"])
router.include_router(search.router, tags=["Search"])
router.include_router(events.router, tags=["Events"])
