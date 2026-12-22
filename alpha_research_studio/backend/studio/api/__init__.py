"""Versioned API router (mounted at /api/v1 behind the proxy-key dependency)."""

from fastapi import APIRouter

from .alphas import router as alphas_router
from .auth import router as auth_router
from .comparisons import router as comparisons_router
from .datasets import router as datasets_router
from .expressions import router as expressions_router
from .registry import router as registry_router
from .simulations import router as simulations_router
from .status import router as status_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(status_router)
router.include_router(registry_router)
router.include_router(expressions_router)
router.include_router(datasets_router)
router.include_router(simulations_router)
router.include_router(alphas_router)
router.include_router(comparisons_router)
