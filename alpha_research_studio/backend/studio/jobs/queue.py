"""DB-backed simulation queue.

* ``claim_next`` atomically moves the oldest pending job to running. SQLite: inside
  ``BEGIN IMMEDIATE`` (one writer at a time). PostgreSQL: ``FOR UPDATE SKIP LOCKED``.
* Completion stores metrics, the result series, per-job resource metrics and the day's
  compute seconds in one transaction.
* Jobs left ``running`` by a dead worker are failed (``worker_lost``) by ``recover_orphans``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import __version__
from ..db import (
    COMPLETED,
    FAILED,
    PENDING,
    RUNNING,
    JobMetrics,
    Simulation,
    SimulationResult,
    WorkerHeartbeat,
    immediate_transaction,
)
from ..db.types import utcnow
from ..services.admission import record_compute
from ..simulation import series
from ..simulation.runner import RunResult


@dataclass(slots=True)
class ClaimedJob:
    id: str
    expression: str
    settings: dict


def claim_next(session: Session, worker_id: str) -> ClaimedJob | None:
    with immediate_transaction(session):
        stmt = (
            select(Simulation)
            .where(Simulation.status == PENDING)
            .order_by(Simulation.created_at, Simulation.id)
            .limit(1)
        )
        if session.get_bind().dialect.name != "sqlite":
            stmt = stmt.with_for_update(skip_locked=True)
        sim = session.execute(stmt).scalar_one_or_none()
        if sim is None:
            return None
        sim.status = RUNNING
        sim.started_at = utcnow()
        sim.worker_id = worker_id
        job = ClaimedJob(sim.id, sim.expression, dict(sim.settings))
    return job


@dataclass(slots=True)
class ResourceUsage:
    wall_seconds: float
    cpu_seconds: float | None
    peak_rss_mb: float | None
    cache_hits: int | None = None
    cache_misses: int | None = None


def complete(session: Session, job_id: str, worker_id: str, result: RunResult, usage: ResourceUsage, code_commit: str | None) -> bool:
    """Store a finished job. Returns False if the job is no longer ours (e.g. timed out)."""
    with immediate_transaction(session):
        sim = session.get(Simulation, job_id)
        if sim is None or sim.status != RUNNING or sim.worker_id != worker_id:
            return False
        now = utcnow()
        sim.status = COMPLETED
        sim.finished_at = now
        sim.sharpe = result.sharpe
        sim.turnover = result.turnover
        sim.fitness = result.fitness
        sim.max_drawdown = result.max_drawdown
        sim.periods = result.periods
        sim.first_bar = result.first_bar
        sim.last_bar = result.last_bar
        sim.n_symbols = result.n_symbols
        sim.data_fingerprint = result.data_fingerprint
        sim.code_commit = code_commit
        sim.studio_version = __version__
        blob = series.encode(result.equity, result.notes)
        session.merge(SimulationResult(simulation_id=job_id, series_gz=blob, n_points=len(result.equity)))
        _record_usage(session, job_id, worker_id, usage, now)
    return True


def fail(session: Session, job_id: str, worker_id: str | None, code: str, message: str, usage: ResourceUsage | None = None) -> bool:
    with immediate_transaction(session):
        sim = session.get(Simulation, job_id)
        if sim is None or sim.status not in (PENDING, RUNNING):
            return False
        if worker_id is not None and sim.worker_id not in (None, worker_id):
            return False
        now = utcnow()
        sim.status = FAILED
        sim.finished_at = now
        sim.error_code = code
        sim.error_message = message[:2000]
        if usage is not None:
            _record_usage(session, job_id, worker_id or "", usage, now)
    return True


def _record_usage(session: Session, job_id: str, worker_id: str, usage: ResourceUsage, now: datetime) -> None:
    session.merge(
        JobMetrics(
            simulation_id=job_id,
            finished_at=now,
            wall_seconds=usage.wall_seconds,
            cpu_seconds=usage.cpu_seconds,
            peak_rss_mb=usage.peak_rss_mb,
            cache_hits=usage.cache_hits,
            cache_misses=usage.cache_misses,
            worker_id=worker_id,
        )
    )
    record_compute(session, usage.wall_seconds, now)


def running_job_of(session: Session, worker_id: str) -> tuple[str, datetime] | None:
    row = session.execute(
        select(Simulation.id, Simulation.started_at).where(Simulation.status == RUNNING, Simulation.worker_id == worker_id)
    ).first()
    return (row[0], row[1]) if row else None


def recover_orphans(session: Session, stale_after_s: int, own_prefix: str | None = None) -> int:
    """Fail running jobs whose worker is gone (stale/missing heartbeat, or a previous run of ours)."""
    now = datetime.now(timezone.utc)
    alive = {
        w
        for (w,) in session.execute(
            select(WorkerHeartbeat.worker_id).where(WorkerHeartbeat.last_seen_at >= now - timedelta(seconds=stale_after_s))
        )
    }
    count = 0
    with immediate_transaction(session):
        rows = session.execute(select(Simulation.id, Simulation.worker_id).where(Simulation.status == RUNNING)).all()
        for sim_id, wid in rows:
            supervisor = (wid or "").split(":")[0]
            if supervisor in alive and not (own_prefix and supervisor == own_prefix):
                continue
            session.execute(
                update(Simulation)
                .where(Simulation.id == sim_id, Simulation.status == RUNNING)
                .values(
                    status=FAILED,
                    finished_at=utcnow(),
                    error_code="worker_lost",
                    error_message="the simulation worker stopped while running this job; please run it again",
                )
            )
            count += 1
    return count


def queue_position(session: Session, sim: Simulation) -> int | None:
    if sim.status != PENDING:
        return None
    ahead = session.execute(
        select(Simulation.id).where(
            Simulation.status == PENDING,
            (Simulation.created_at < sim.created_at) | ((Simulation.created_at == sim.created_at) & (Simulation.id < sim.id)),
        )
    ).all()
    return len(ahead) + 1
