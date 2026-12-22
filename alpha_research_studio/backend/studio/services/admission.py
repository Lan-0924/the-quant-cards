"""Admission control for simulation jobs.

Order of checks for a submission of ``n`` jobs (one per universe):

1. Global protection -> **503 Service Unavailable** with ``Retry-After``:
   * no live worker (heartbeat older than ``STUDIO_WORKER_HEARTBEAT_STALE_S``),
   * host memory available below ``STUDIO_MIN_AVAILABLE_MEMORY_MB``,
   * pending jobs + n above ``STUDIO_GLOBAL_MAX_QUEUE``,
   * jobs admitted today + n above ``STUDIO_GLOBAL_DAILY_JOB_LIMIT``,
   * compute seconds used today at/above ``STUDIO_GLOBAL_DAILY_COMPUTE_SECONDS``.
2. Per-user quotas -> **429 Too Many Requests**:
   * active jobs: pending + n must fit in ``max_queued`` plus the user's free running slots,
   * submissions today + n above ``STUDIO_USER_DAILY_LIMIT``.

``admit`` must run inside ``db.immediate_transaction`` together with the job inserts and
``record_admission`` so that concurrent submissions are serialised and cannot overshoot.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import PENDING, RUNNING, ComputeLedger, Simulation, WorkerHeartbeat
from ..errors import ServiceUnavailable, TooManyRequests
from .quotas import user_counts


def _available_memory_mb() -> float | None:
    try:
        import psutil

        return psutil.virtual_memory().available / (1024 * 1024)
    except Exception:  # pragma: no cover - psutil unavailable
        return None


def utc_day(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).strftime("%Y-%m-%d")


def seconds_until_utc_midnight(now: datetime | None = None) -> int:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(60, int((tomorrow - now).total_seconds()))


@dataclass(slots=True)
class SystemStatus:
    accepting_jobs: bool
    code: str | None
    reason: str | None
    retry_after_s: int | None
    queue_depth: int
    max_queue: int
    running: int
    workers_alive: int
    worker_slots: int
    jobs_today: int
    daily_job_limit: int
    compute_seconds_today: float
    daily_compute_seconds: int

    def to_dict(self) -> dict:
        return asdict(self)


def _ledger(session: Session, day: str) -> ComputeLedger | None:
    return session.get(ComputeLedger, day)


def system_status(session: Session, settings: Settings, *, n_jobs: int = 0, now: datetime | None = None) -> SystemStatus:
    now = now or datetime.now(timezone.utc)
    stale_before = now - timedelta(seconds=settings.worker_heartbeat_stale_s)
    alive = session.execute(
        select(func.count(), func.coalesce(func.sum(WorkerHeartbeat.concurrency), 0)).where(
            WorkerHeartbeat.last_seen_at >= stale_before
        )
    ).one()
    workers_alive, worker_slots = int(alive[0]), int(alive[1])

    counts = dict(
        session.execute(
            select(Simulation.status, func.count())
            .where(Simulation.status.in_((PENDING, RUNNING)))
            .group_by(Simulation.status)
        ).all()
    )
    pending, running = int(counts.get(PENDING, 0)), int(counts.get(RUNNING, 0))

    ledger = _ledger(session, utc_day(now))
    jobs_today = ledger.jobs_admitted if ledger else 0
    compute_today = float(ledger.compute_seconds) if ledger else 0.0

    code = reason = None
    retry: int | None = None
    if workers_alive == 0:
        code, reason, retry = "workers_offline", "simulation workers are offline", settings.overload_retry_after_s
    else:
        mem = _available_memory_mb()
        if mem is not None and mem < settings.min_available_memory_mb:
            code, reason, retry = "overloaded", "the simulation server is overloaded", settings.overload_retry_after_s
        # n_jobs == 0 is a status probe: "would one more job fit?"
        elif pending + max(n_jobs, 1) > settings.global_max_queue:
            code, reason, retry = "queue_full", "the simulation queue is full", settings.overload_retry_after_s
        elif jobs_today + max(n_jobs, 1) > settings.global_daily_job_limit:
            code, reason, retry = "daily_capacity", "today's simulation capacity has been reached", seconds_until_utc_midnight(now)
        elif compute_today >= settings.global_daily_compute_seconds:
            code, reason, retry = "daily_compute", "today's compute budget has been used", seconds_until_utc_midnight(now)

    return SystemStatus(
        accepting_jobs=code is None,
        code=code,
        reason=reason,
        retry_after_s=retry,
        queue_depth=pending,
        max_queue=settings.global_max_queue,
        running=running,
        workers_alive=workers_alive,
        worker_slots=worker_slots,
        jobs_today=jobs_today,
        daily_job_limit=settings.global_daily_job_limit,
        compute_seconds_today=round(compute_today, 1),
        daily_compute_seconds=settings.global_daily_compute_seconds,
    )


def admit(session: Session, settings: Settings, user_id: str, n_jobs: int, now: datetime | None = None) -> None:
    """Raise if ``n_jobs`` new jobs for ``user_id`` may not be queued right now."""
    if n_jobs <= 0:
        raise ValueError("n_jobs must be positive")
    status = system_status(session, settings, n_jobs=n_jobs, now=now)
    if not status.accepting_jobs:
        raise ServiceUnavailable(
            status.reason or "simulations are temporarily unavailable",
            code=status.code or "service_unavailable",
            headers={"Retry-After": str(status.retry_after_s or settings.overload_retry_after_s)},
            details={"retry_after_s": status.retry_after_s},
        )

    running, queued, today = user_counts(session, user_id)
    capacity = settings.user_max_queued + max(0, settings.user_max_running - running)
    if queued + n_jobs > capacity:
        raise TooManyRequests(
            f"you can have at most {settings.user_max_running} running and {settings.user_max_queued} queued "
            f"simulations; wait for current simulations to finish",
            code="user_queue_limit",
            details={"running": running, "queued": queued, "requested": n_jobs, "capacity": capacity},
            headers={"Retry-After": "30"},
        )
    if today + n_jobs > settings.user_daily_limit:
        raise TooManyRequests(
            f"daily limit of {settings.user_daily_limit} simulations reached",
            code="user_daily_limit",
            details={"today": today, "requested": n_jobs, "daily_limit": settings.user_daily_limit},
            headers={"Retry-After": str(seconds_until_utc_midnight(now))},
        )


def record_admission(session: Session, n_jobs: int, now: datetime | None = None) -> None:
    day = utc_day(now)
    ledger = _ledger(session, day)
    if ledger is None:
        session.add(ComputeLedger(day=day, jobs_admitted=n_jobs, compute_seconds=0.0))
    else:
        ledger.jobs_admitted += n_jobs


def record_compute(session: Session, seconds: float, now: datetime | None = None) -> None:
    day = utc_day(now)
    ledger = _ledger(session, day)
    if ledger is None:
        session.add(ComputeLedger(day=day, jobs_admitted=0, compute_seconds=float(seconds)))
    else:
        ledger.compute_seconds += float(seconds)
