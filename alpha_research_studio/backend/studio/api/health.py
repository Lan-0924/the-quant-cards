"""Liveness/readiness probe (no authentication, no sensitive data)."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from .. import __version__
from ..db import get_engine

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness and database connectivity")
def health() -> dict:
    db_ok = True
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # pragma: no cover - reported, not raised
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "version": __version__}
