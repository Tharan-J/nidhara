"""Top-level /api/v1 router."""

from fastapi import APIRouter

from app.api.v1.cases import router as cases_router
from app.api.v1.evidence import router as evidence_router
from app.api.v1.intake import router as intake_router
from app.api.v1.verification import router as verification_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(intake_router)
api_v1_router.include_router(evidence_router)
api_v1_router.include_router(verification_router)
api_v1_router.include_router(cases_router)
