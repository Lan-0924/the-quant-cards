"""Simulation worker: a supervisor process with N long-lived compute children.

    python -m studio.jobs.worker                 # concurrency from STUDIO_WORKER_CONCURRENCY
    python -m studio.jobs.worker --concurrency 2

* Each child claims jobs from the database (atomic), runs them with the QuantCard engine and
  stores results. Children keep a byte-bounded matrix cache across jobs.
* The supervisor writes a heartbeat row (used by admission control: no live worker means new
  jobs are refused), kills a child whose job exceeds ``STUDIO_JOB_TIMEOUT_S`` and fails that
  job (``timeout``), detects crashed children (``worker_crashed``, e.g. killed for memory),
  respawns children, and fails jobs left running by a previous worker (``worker_lost``).
* Per job it records wall time, process CPU time and peak RSS (``job_metrics``); wall time
  feeds the global daily compute budget.
* ``STUDIO_JOB_MEMORY_LIMIT_MB`` (POSIX only) caps each child's address space with
  ``RLIMIT_AS``. Windows has no equivalent; the limit is then not enforced (logged).
"""

from __future__ import annotations

import argparse
import logging
import multiprocessing as mp
import os
import signal
import socket
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from ..config import Settings, get_settings
from ..db import WorkerHeartbeat, immediate_transaction, new_session
from ..db.types import utcnow
from ..errors import DataUnavailable
from ..logging_setup import configure_logging
from . import queue

log = logging.getLogger("studio.worker")


# --------------------------------------------------------------------------------------------
# Child process
# --------------------------------------------------------------------------------------------


def make_provider(settings: Settings):
    if settings.data_provider == "synthetic":
        from ..simulation.synthetic import SyntheticProvider

        return SyntheticProvider()
    from ..quantcard.provider import QuantCardProvider

    return QuantCardProvider()


class PeakRssSampler:
    """Samples this process's RSS in a background thread while a job runs."""

    def __init__(self, interval: float = 0.05):
        self.interval = interval
        self.peak = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        try:
            import psutil

            self._proc = psutil.Process()
        except Exception:  # pragma: no cover
            self._proc = None

    def _sample(self) -> None:
        if self._proc is not None:
            self.peak = max(self.peak, self._proc.memory_info().rss)

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            self._sample()

    def __enter__(self):
        self._sample()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread:
            self._thread.join()
        self._sample()
        return False

    @property
    def peak_mb(self) -> float | None:
        return self.peak / (1024 * 1024) if self._proc is not None else None

    def cpu_seconds(self) -> float | None:
        if self._proc is None:
            return None
        t = self._proc.cpu_times()
        return float(t.user + t.system)


def _apply_memory_limit(limit_mb: int) -> None:
    if limit_mb <= 0:
        return
    try:
        import resource  # POSIX only

        limit = limit_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        log.info("child address-space limit set to %d MB", limit_mb)
    except (ImportError, ValueError, OSError):
        log.warning("STUDIO_JOB_MEMORY_LIMIT_MB is not enforceable on this platform; relying on admission memory checks")


def run_job(session, job: queue.ClaimedJob, worker_id: str, provider, ctx, commit: str | None) -> str:
    """Run one claimed job to completion or failure. Returns the final status."""
    from ..simulation.runner import SimulationError, run_simulation
    from ..simulation.settings import period_bounds

    s = job.settings
    lo, hi = period_bounds(date.fromisoformat(s["start"]), date.fromisoformat(s["end"]))
    sampler = PeakRssSampler()
    cache = getattr(provider, "cache", None)
    hits0, misses0 = (cache.hits, cache.misses) if cache else (None, None)
    cpu0 = sampler.cpu_seconds()
    t0 = time.perf_counter()

    def usage() -> queue.ResourceUsage:
        cpu1 = sampler.cpu_seconds()
        return queue.ResourceUsage(
            wall_seconds=time.perf_counter() - t0,
            cpu_seconds=(cpu1 - cpu0) if cpu0 is not None and cpu1 is not None else None,
            peak_rss_mb=sampler.peak_mb,
            cache_hits=(cache.hits - hits0) if cache else None,
            cache_misses=(cache.misses - misses0) if cache else None,
        )

    try:
        with sampler:
            result = run_simulation(
                job.expression,
                universe=s["universe"],
                start=lo,
                end=hi,
                cost_bps=float(s["cost_bps"]),
                provider=provider,
                ctx=ctx,
            )
        queue.complete(session, job.id, worker_id, result, usage(), commit)
        return "completed"
    except SimulationError as exc:
        queue.fail(session, job.id, worker_id, exc.code, exc.message, usage())
    except DataUnavailable as exc:
        queue.fail(session, job.id, worker_id, "data_unavailable", exc.message, usage())
    except MemoryError:
        queue.fail(session, job.id, worker_id, "out_of_memory", "the simulation needed more memory than is available", usage())
    except Exception:  # noqa: BLE001 - never leak internals to users
        log.exception("job %s failed", job.id)
        queue.fail(session, job.id, worker_id, "internal_error", "the simulation failed because of an internal error", usage())
    return "failed"


def child_main(supervisor_id: str, slot: int, stop) -> None:  # pragma: no cover - runs in a subprocess
    # Children stop only via the supervisor's stop event (finish the current job first); a
    # SIGINT/SIGTERM sent to the whole process group must not kill them mid-job.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    settings = get_settings()
    configure_logging(settings.log_level)
    _apply_memory_limit(settings.job_memory_limit_mb)
    worker_id = f"{supervisor_id}:{slot}"
    from ..quantcard.bootstrap import repo_commit
    from ..registry.service import validation_context

    provider = make_provider(settings)
    ctx = validation_context(settings)
    commit = repo_commit() if settings.data_provider == "quantcard" else None
    session = new_session()
    log.info("worker child %s ready (provider=%s)", worker_id, settings.data_provider)
    try:
        while not stop.is_set():
            try:
                job = queue.claim_next(session, worker_id)
            except Exception:  # noqa: BLE001 - DB hiccup; retry
                log.exception("claim failed")
                session.rollback()
                time.sleep(settings.worker_poll_interval_s)
                continue
            if job is None:
                stop.wait(settings.worker_poll_interval_s)
                continue
            log.info("job %s start (%s)", job.id, job.settings.get("universe"))
            status = run_job(session, job, worker_id, provider, ctx, commit)
            log.info("job %s %s", job.id, status)
    finally:
        session.close()


# --------------------------------------------------------------------------------------------
# Supervisor
# --------------------------------------------------------------------------------------------


@dataclass
class _Slot:
    index: int
    process: mp.Process | None = None


class Supervisor:
    def __init__(self, settings: Settings | None = None, concurrency: int | None = None):
        self.settings = settings or get_settings()
        self.concurrency = concurrency or self.settings.worker_concurrency
        host = socket.gethostname()[:20]
        self.id = f"{host}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self.ctx = mp.get_context("spawn")
        self.stop_event = self.ctx.Event()
        self.slots = [_Slot(i) for i in range(self.concurrency)]
        self.started_at = utcnow()

    def worker_id(self, slot: _Slot) -> str:
        return f"{self.id}:{slot.index}"

    def _spawn(self, slot: _Slot) -> None:
        p = self.ctx.Process(target=child_main, args=(self.id, slot.index, self.stop_event), name=f"studio-child-{slot.index}", daemon=False)
        p.start()
        slot.process = p
        log.info("spawned child %s (pid %s)", self.worker_id(slot), p.pid)

    def heartbeat(self, session) -> None:
        from sqlalchemy import func, select

        from ..db import RUNNING, Simulation

        busy = session.execute(
            select(func.count()).where(Simulation.status == RUNNING, Simulation.worker_id.like(f"{self.id}:%"))
        ).scalar_one()
        with immediate_transaction(session):
            hb = session.get(WorkerHeartbeat, self.id)
            if hb is None:
                hb = WorkerHeartbeat(
                    worker_id=self.id,
                    hostname=socket.gethostname()[:255],
                    pid=os.getpid(),
                    concurrency=self.concurrency,
                    started_at=self.started_at,
                )
                session.add(hb)
            hb.busy = int(busy)
            hb.concurrency = self.concurrency
            hb.last_seen_at = utcnow()

    def _check_slots(self, session) -> None:
        timeout = timedelta(seconds=self.settings.job_timeout_s)
        now = datetime.now(timezone.utc)
        for slot in self.slots:
            p = slot.process
            wid = self.worker_id(slot)
            if p is None or not p.is_alive():
                code = p.exitcode if p is not None else None
                running = queue.running_job_of(session, wid)
                if running:
                    queue.fail(
                        session,
                        running[0],
                        wid,
                        "worker_crashed",
                        "the simulation process stopped unexpectedly (possibly out of memory); please try a shorter period or smaller universe",
                    )
                if p is not None:
                    log.warning("child %s exited with code %s; respawning", wid, code)
                if not self.stop_event.is_set():
                    self._spawn(slot)
                continue
            running = queue.running_job_of(session, wid)
            if running and running[1] is not None and now - running[1] > timeout:
                log.warning("job %s exceeded %ss on %s; killing child", running[0], self.settings.job_timeout_s, wid)
                p.kill()
                p.join(10)
                queue.fail(
                    session,
                    running[0],
                    wid,
                    "timeout",
                    f"the simulation exceeded the {self.settings.job_timeout_s}s time limit",
                )
                self._spawn(slot)

    def run(self, max_seconds: float | None = None) -> None:
        session = new_session()
        deadline = time.monotonic() + max_seconds if max_seconds else None
        try:
            lost = queue.recover_orphans(session, self.settings.worker_heartbeat_stale_s)
            if lost:
                log.warning("failed %d job(s) left running by a previous worker", lost)
            for slot in self.slots:
                self._spawn(slot)
            last_beat = 0.0
            while not self.stop_event.is_set():
                if deadline and time.monotonic() >= deadline:
                    break
                now = time.monotonic()
                if now - last_beat >= self.settings.worker_heartbeat_interval_s:
                    self.heartbeat(session)
                    queue.recover_orphans(session, self.settings.worker_heartbeat_stale_s)
                    last_beat = now
                self._check_slots(session)
                self.stop_event.wait(0.5)
        finally:
            self.shutdown(session)
            session.close()

    def shutdown(self, session) -> None:
        """Stop claiming, let running jobs finish (bounded by the job timeout), then stop."""
        self.stop_event.set()
        deadline = time.monotonic() + self.settings.job_timeout_s
        for slot in self.slots:
            p = slot.process
            if p is None:
                continue
            p.join(max(0.0, deadline - time.monotonic()))
            if p.is_alive():
                p.kill()
                p.join(10)
            # A child that was killed (or died) while holding a job leaves it running: fail it.
            running = queue.running_job_of(session, self.worker_id(slot))
            if running:
                queue.fail(session, running[0], self.worker_id(slot), "worker_lost", "the simulation worker was stopped; please run it again")
        with immediate_transaction(session):
            hb = session.get(WorkerHeartbeat, self.id)
            if hb is not None:
                session.delete(hb)
        log.info("supervisor %s stopped", self.id)


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - CLI
    parser = argparse.ArgumentParser(description="QuantCard Alpha Research Studio simulation worker")
    parser.add_argument("--concurrency", type=int, default=None, help="compute children (default STUDIO_WORKER_CONCURRENCY)")
    args = parser.parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)
    sup = Supervisor(settings, args.concurrency)

    def _stop(signum, frame):
        log.info("signal %s: shutting down", signum)
        sup.stop_event.set()

    signal.signal(signal.SIGINT, _stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _stop)
    log.info("supervisor %s starting with %d child(ren)", sup.id, sup.concurrency)
    sup.run()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
