"""Per-user quota usage (counts). Admission decisions live in ``services.admission``."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..schemas import QuotaUsage
from ..config import get_settings
from ..db import PENDING, RUNNING, Simulation


def utc_day_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def user_counts(session: Session, user_id: str) -> tuple[int, int, int]:
    """``(running, queued, submitted_today)`` for one user."""
    rows = session.execute(
        select(Simulation.status, func.count())
        .where(Simulation.user_id == user_id, Simulation.status.in_((PENDING, RUNNING)))
        .group_by(Simulation.status)
    ).all()
    by_status = {status: int(n) for status, n in rows}
    today = session.scalar(
        select(func.count())
        .select_from(Simulation)
        .where(Simulation.user_id == user_id, Simulation.created_at >= utc_day_start())
    )
    return by_status.get(RUNNING, 0), by_status.get(PENDING, 0), int(today or 0)


def quota_usage(session: Session, user_id: str) -> QuotaUsage:
    s = get_settings()
    running, queued, today = user_counts(session, user_id)
    return QuotaUsage(
        running=running,
        queued=queued,
        today=today,
        max_running=s.user_max_running,
        max_queued=s.user_max_queued,
        daily_limit=s.user_daily_limit,
    )
