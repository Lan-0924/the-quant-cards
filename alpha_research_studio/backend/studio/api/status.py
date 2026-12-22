"""Public service status (capacity and availability; no user or host details)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import get_db
from ..services.admission import system_status
from .deps import rate_limited, settings_dep

router = APIRouter(tags=["status"], dependencies=[Depends(rate_limited("default", "rate_default_per_min"))])


class ServiceStatusOut(BaseModel):
    accepting_jobs: bool
    code: str | None
    reason: str | None
    retry_after_s: int | None
    queue_depth: int
    max_queue: int
    running: int
    worker_slots: int
    jobs_today: int
    daily_job_limit: int


@router.get("/status", response_model=ServiceStatusOut, summary="Simulation service availability")
def get_status(session: Session = Depends(get_db), settings: Settings = Depends(settings_dep)) -> ServiceStatusOut:
    s = system_status(session, settings)
    return ServiceStatusOut(
        accepting_jobs=s.accepting_jobs,
        code=s.code,
        reason=s.reason,
        retry_after_s=s.retry_after_s,
        queue_depth=s.queue_depth,
        max_queue=s.max_queue,
        running=s.running,
        worker_slots=s.worker_slots,
        jobs_today=s.jobs_today,
        daily_job_limit=s.daily_job_limit,
    )
