"""Simulation API, worker and admission control (synthetic data provider, in-process worker)."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

from .conftest import headers, make_identity

BODY = {
    "expression": "rank( ts_mean(close, window=24) )",
    "settings": {"universes": ["U20"], "start": "2024-01-01", "end": "2024-02-29", "cost_bps": 5},
}


@pytest.fixture()
def sim_env(studio_env, monkeypatch):
    from studio.config import reset_settings_cache

    monkeypatch.setenv("STUDIO_DATA_PROVIDER", "synthetic")
    reset_settings_cache()
    yield studio_env
    reset_settings_cache()


@pytest.fixture()
def api(sim_env):
    from fastapi.testclient import TestClient

    from studio.main import create_app

    with TestClient(create_app()) as c:
        yield c


def heartbeat(concurrency: int = 1, age_s: float = 0.0, worker_id: str = "test-worker") -> None:
    from studio.db import WorkerHeartbeat, session_scope

    seen = datetime.now(timezone.utc) - timedelta(seconds=age_s)
    with session_scope() as s:
        hb = s.get(WorkerHeartbeat, worker_id) or WorkerHeartbeat(worker_id=worker_id, hostname="h", pid=1, concurrency=concurrency)
        hb.last_seen_at = seen
        hb.concurrency = concurrency
        s.merge(hb)


def work(n: int | None = None, worker_id: str = "test-worker:0") -> list[str]:
    """Run queued jobs in-process like a worker child would."""
    from studio.config import get_settings
    from studio.db import new_session
    from studio.jobs import queue
    from studio.jobs.worker import make_provider, run_job
    from studio.registry.service import validation_context

    settings = get_settings()
    provider = make_provider(settings)
    ctx = validation_context(settings)
    session = new_session()
    done: list[str] = []
    try:
        while n is None or len(done) < n:
            job = queue.claim_next(session, worker_id)
            if job is None:
                break
            run_job(session, job, worker_id, provider, ctx, None)
            done.append(job.id)
    finally:
        session.close()
    return done


def test_submit_run_and_read_result(api, alice):
    heartbeat()
    r = api.post("/api/v1/simulations", json=BODY, headers=alice)
    assert r.status_code == 202, r.text
    out = r.json()
    assert out["canonical"] == "rank(ts_mean(close:last, window=24))"
    (sim,) = out["simulations"]
    assert sim["status"] == "pending" and sim["queue_position"] == 1 and sim["universe"] == "U20"
    assert sim["expression"] == out["canonical"] and len(sim["expression_id"]) == 16

    assert work() == [sim["id"]]
    d = api.get(f"/api/v1/simulations/{sim['id']}", headers=alice).json()
    assert d["status"] == "completed", d
    for k in ("sharpe", "turnover", "fitness", "max_drawdown"):
        assert isinstance(d[k], float)
    assert d["periods"] == 60 * 24 and d["n_symbols"] == 25
    assert d["first_bar"].startswith("2024-01-01T00:00") and d["last_bar"].startswith("2024-02-29T23:00")
    assert d["methodology"]["execution_lag_bars"] == 1 and d["settings"]["cost_bps"] == 5
    assert d["data_fingerprint"] == "synthetic"
    # No server paths in any response.
    assert ":\\" not in r.text and "research_data" not in str(d)

    hourly = api.get(f"/api/v1/simulations/{sim['id']}/result", headers=alice).json()
    daily = api.get(f"/api/v1/simulations/{sim['id']}/result?resolution=1d", headers=alice).json()
    assert len(hourly["t"]) == 60 * 24 and len(daily["t"]) == 60
    assert daily["equity"][-1] == hourly["equity"][-1]
    assert hourly["t"][0] == int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp())

    # Determinism: the same submission gives identical metrics and curve.
    r2 = api.post("/api/v1/simulations", json=BODY, headers=alice).json()["simulations"][0]
    work()
    d2 = api.get(f"/api/v1/simulations/{r2['id']}", headers=alice).json()
    assert [d2[k] for k in ("sharpe", "turnover", "fitness", "max_drawdown")] == [
        d[k] for k in ("sharpe", "turnover", "fitness", "max_drawdown")
    ]
    assert api.get(f"/api/v1/simulations/{r2['id']}/result", headers=alice).json()["equity"] == hourly["equity"]


def test_job_metrics_and_compute_ledger_recorded(api, alice):
    from studio.db import ComputeLedger, JobMetrics, session_scope
    from studio.services.admission import utc_day

    heartbeat()
    sid = api.post("/api/v1/simulations", json=BODY, headers=alice).json()["simulations"][0]["id"]
    work()
    with session_scope() as s:
        m = s.get(JobMetrics, sid)
        assert m is not None and m.wall_seconds > 0 and m.peak_rss_mb and m.peak_rss_mb > 10
        assert m.cpu_seconds is not None and m.worker_id == "test-worker:0"
        ledger = s.get(ComputeLedger, utc_day())
        assert ledger.jobs_admitted == 1 and ledger.compute_seconds == pytest.approx(m.wall_seconds)


def test_batch_over_universes_and_history_filters(api, alice):
    heartbeat()
    body = {**BODY, "label": "momentum", "settings": {**BODY["settings"], "universes": ["U100", "U20", "U50", "U80"]}}
    out = api.post("/api/v1/simulations", json=body, headers=alice).json()
    sims = out["simulations"]
    assert [s["universe"] for s in sims] == ["U20", "U50", "U80", "U100"]
    assert len({s["group_id"] for s in sims}) == 1 and [s["queue_position"] for s in sims] == [1, 2, 3, 4]
    work()
    listing = api.get(f"/api/v1/simulations?group_id={out['group_id']}", headers=alice).json()
    assert listing["total"] == 4 and all(s["status"] == "completed" for s in listing["items"])
    assert {s["n_symbols"] for s in listing["items"]} == {25, 60, 95, 120}
    assert api.get("/api/v1/simulations?universe=U50", headers=alice).json()["total"] == 1
    assert api.get("/api/v1/simulations?q=moment", headers=alice).json()["total"] == 4
    assert api.get("/api/v1/simulations?status=failed", headers=alice).json()["total"] == 0
    assert api.get("/api/v1/simulations?limit=2&offset=3", headers=alice).json()["items"].__len__() == 1


def test_invalid_submissions(api, alice):
    heartbeat()
    r = api.post("/api/v1/simulations", json={**BODY, "expression": "rank(foo)"}, headers=alice)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_expression"
    assert r.json()["error"]["span"] == [5, 8]
    for settings in (
        {"universes": ["U30"], "start": "2024-01-01", "end": "2024-02-01"},
        {"universes": ["U20"], "start": "2020-01-01", "end": "2024-02-01"},
        {"universes": ["U20"], "start": "2024-01-01", "end": "2024-02-01", "cost_bps": -1},
        {"universes": ["U20"], "start": "2024-01-01", "end": "2024-02-01", "frequency": "5m"},
    ):
        r = api.post("/api/v1/simulations", json={**BODY, "settings": settings}, headers=alice)
        assert r.status_code == 422, settings


def test_auth_and_tenancy(api, alice, bob):
    heartbeat()
    assert api.post("/api/v1/simulations", json=BODY, headers=headers()).status_code == 401
    assert api.get("/api/v1/simulations", headers=headers()).status_code == 401
    sid = api.post("/api/v1/simulations", json=BODY, headers=alice).json()["simulations"][0]["id"]
    work()
    for path in (f"/api/v1/simulations/{sid}", f"/api/v1/simulations/{sid}/result"):
        r = api.get(path, headers=bob)
        assert r.status_code == 404 and r.json()["error"]["code"] == "simulation_not_found"
    assert api.post(f"/api/v1/simulations/{sid}/cancel", headers=bob).status_code == 404
    assert api.get("/api/v1/simulations", headers=bob).json()["total"] == 0
    assert api.get("/api/v1/simulations/" + "x" * 40, headers=alice).status_code == 404


def test_result_not_ready_and_cancel(api, alice):
    heartbeat()
    sid = api.post("/api/v1/simulations", json=BODY, headers=alice).json()["simulations"][0]["id"]
    r = api.get(f"/api/v1/simulations/{sid}/result", headers=alice)
    assert r.status_code == 409 and r.json()["error"]["code"] == "result_not_ready"
    c = api.post(f"/api/v1/simulations/{sid}/cancel", headers=alice)
    assert c.status_code == 200 and c.json()["status"] == "failed" and c.json()["error_code"] == "cancelled"
    assert api.post(f"/api/v1/simulations/{sid}/cancel", headers=alice).status_code == 409
    assert work() == []


def test_failed_job_reports_safe_error(api, alice, monkeypatch):
    from studio.simulation import runner

    heartbeat()
    sid = api.post("/api/v1/simulations", json=BODY, headers=alice).json()["simulations"][0]["id"]

    def boom(*a, **k):
        raise RuntimeError("secret path E:\\data\\x.parquet exploded")

    monkeypatch.setattr(runner, "run_simulation", boom)
    work()
    d = api.get(f"/api/v1/simulations/{sid}", headers=alice).json()
    assert d["status"] == "failed" and d["error_code"] == "internal_error"
    assert "parquet" not in d["error_message"] and "E:\\" not in d["error_message"]


# --------------------------------------------------------------------------------------------
# Admission: per-user quotas (429) and global protection (503)
# --------------------------------------------------------------------------------------------


def _code(r) -> str:
    return r.json()["error"]["code"]


def test_user_queue_and_daily_limits(api, alice, bob, monkeypatch):
    from studio.config import reset_settings_cache

    heartbeat(concurrency=4)
    one = {**BODY}
    # 1 running + 3 queued = 4 pending at most before anything runs.
    for _ in range(4):
        assert api.post("/api/v1/simulations", json=one, headers=alice).status_code == 202
    r = api.post("/api/v1/simulations", json=one, headers=alice)
    assert r.status_code == 429 and _code(r) == "user_queue_limit" and "Retry-After" in r.headers
    # Other users are unaffected.
    assert api.post("/api/v1/simulations", json=one, headers=bob).status_code == 202
    # A batch larger than the remaining capacity is refused as a whole.
    big = {**BODY, "settings": {**BODY["settings"], "universes": ["U20", "U50"]}}
    work(1)  # alice's first job leaves the queue -> capacity for one more
    r = api.post("/api/v1/simulations", json=big, headers=alice)
    assert r.status_code == 429 and _code(r) == "user_queue_limit"

    monkeypatch.setenv("STUDIO_USER_DAILY_LIMIT", "6")
    reset_settings_cache()
    work()
    assert api.post("/api/v1/simulations", json=one, headers=alice).status_code == 202  # 5th today
    r = api.post("/api/v1/simulations", json=big, headers=alice)  # would be 7
    assert r.status_code == 429 and _code(r) == "user_daily_limit"


def test_global_queue_full(api, monkeypatch):
    from studio.config import reset_settings_cache

    monkeypatch.setenv("STUDIO_GLOBAL_MAX_QUEUE", "3")
    reset_settings_cache()
    heartbeat()
    users = [headers(make_identity(sub=f"u{i}", email=f"u{i}@example.com")) for i in range(4)]
    for h in users[:3]:
        assert api.post("/api/v1/simulations", json=BODY, headers=h).status_code == 202
    r = api.post("/api/v1/simulations", json=BODY, headers=users[3])
    assert r.status_code == 503 and _code(r) == "queue_full" and int(r.headers["Retry-After"]) > 0
    st = api.get("/api/v1/status", headers=headers()).json()
    assert st["accepting_jobs"] is False and st["queue_depth"] == 3


def test_global_daily_job_and_compute_limits(api, alice, bob, monkeypatch):
    from studio.config import reset_settings_cache
    from studio.db import session_scope
    from studio.services.admission import record_compute

    monkeypatch.setenv("STUDIO_GLOBAL_DAILY_JOB_LIMIT", "2")
    reset_settings_cache()
    heartbeat()
    assert api.post("/api/v1/simulations", json=BODY, headers=alice).status_code == 202
    assert api.post("/api/v1/simulations", json=BODY, headers=bob).status_code == 202
    r = api.post("/api/v1/simulations", json=BODY, headers=bob)
    assert r.status_code == 503 and _code(r) == "daily_capacity"

    monkeypatch.setenv("STUDIO_GLOBAL_DAILY_JOB_LIMIT", "100")
    monkeypatch.setenv("STUDIO_GLOBAL_DAILY_COMPUTE_SECONDS", "60")
    reset_settings_cache()
    with session_scope() as s:
        record_compute(s, 61.0)
    r = api.post("/api/v1/simulations", json=BODY, headers=bob)
    assert r.status_code == 503 and _code(r) == "daily_compute"


def test_no_live_worker_or_low_memory_rejects(api, alice, monkeypatch):
    from studio.services import admission

    r = api.post("/api/v1/simulations", json=BODY, headers=alice)
    assert r.status_code == 503 and _code(r) == "workers_offline"
    heartbeat(age_s=3600)  # stale heartbeat
    assert _code(api.post("/api/v1/simulations", json=BODY, headers=alice)) == "workers_offline"
    heartbeat()
    monkeypatch.setattr(admission, "_available_memory_mb", lambda: 10.0)
    r = api.post("/api/v1/simulations", json=BODY, headers=alice)
    assert r.status_code == 503 and _code(r) == "overloaded"
    monkeypatch.setattr(admission, "_available_memory_mb", lambda: 1e6)
    assert api.post("/api/v1/simulations", json=BODY, headers=alice).status_code == 202


def test_concurrent_submissions_respect_limits(api, monkeypatch):
    """Threads racing to submit can never exceed the global queue size."""
    from studio.config import reset_settings_cache

    monkeypatch.setenv("STUDIO_GLOBAL_MAX_QUEUE", "5")
    monkeypatch.setenv("STUDIO_RATE_SUBMIT_PER_MIN", "1000")
    reset_settings_cache()
    heartbeat()
    users = [headers(make_identity(sub=f"c{i}", email=f"c{i}@example.com")) for i in range(12)]
    codes: list[int] = []
    lock = threading.Lock()
    barrier = threading.Barrier(len(users))

    def go(h):
        barrier.wait()
        r = api.post("/api/v1/simulations", json=BODY, headers=h)
        with lock:
            codes.append(r.status_code)

    threads = [threading.Thread(target=go, args=(h,)) for h in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert codes.count(202) == 5 and codes.count(503) == 7, codes

    from sqlalchemy import func, select

    from studio.db import Simulation, session_scope

    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(Simulation)) == 5


# --------------------------------------------------------------------------------------------
# Worker supervision: orphan recovery, timeout, crash
# --------------------------------------------------------------------------------------------


def test_orphaned_running_jobs_are_failed(api, alice):
    from studio.config import get_settings
    from studio.db import new_session
    from studio.jobs import queue

    heartbeat()
    sid = api.post("/api/v1/simulations", json=BODY, headers=alice).json()["simulations"][0]["id"]
    s = new_session()
    try:
        assert queue.claim_next(s, "dead-supervisor:0").id == sid
        # The live heartbeat belongs to another worker; the claiming supervisor has none.
        assert queue.recover_orphans(s, get_settings().worker_heartbeat_stale_s) == 1
    finally:
        s.close()
    d = api.get(f"/api/v1/simulations/{sid}", headers=alice).json()
    assert d["status"] == "failed" and d["error_code"] == "worker_lost"


def test_late_completion_after_timeout_is_discarded(api, alice):
    from studio.db import new_session
    from studio.jobs import queue

    heartbeat()
    sid = api.post("/api/v1/simulations", json=BODY, headers=alice).json()["simulations"][0]["id"]
    s = new_session()
    try:
        job = queue.claim_next(s, "w:0")
        assert queue.fail(s, job.id, "w:0", "timeout", "too slow")
        from studio.jobs.worker import make_provider, run_job
        from studio.config import get_settings
        from studio.registry.service import validation_context

        st = get_settings()
        # A result arriving after the timeout must not overwrite the failure.
        run_job(s, job, "w:0", make_provider(st), validation_context(st), None)
    finally:
        s.close()
    d = api.get(f"/api/v1/simulations/{sid}", headers=alice).json()
    assert d["status"] == "failed" and d["error_code"] == "timeout"


@pytest.mark.slow
def test_supervisor_runs_jobs_and_sets_heartbeat(api, alice, monkeypatch):
    """Real supervisor with a spawned child process (synthetic provider with an artificial delay)."""
    from studio.config import get_settings, reset_settings_cache
    from studio.db import WorkerHeartbeat, session_scope
    from studio.jobs.worker import Supervisor

    monkeypatch.setenv("STUDIO_JOB_TIMEOUT_S", "5")
    monkeypatch.setenv("STUDIO_WORKER_POLL_INTERVAL_S", "0.2")
    monkeypatch.setenv("STUDIO_WORKER_HEARTBEAT_INTERVAL_S", "0.5")
    monkeypatch.setenv("STUDIO_SYNTHETIC_DELAY_S", "0")
    reset_settings_cache()
    heartbeat()
    fast = api.post("/api/v1/simulations", json=BODY, headers=alice).json()["simulations"][0]["id"]

    sup = Supervisor(get_settings(), concurrency=1)
    t = threading.Thread(target=sup.run, kwargs={"max_seconds": 120}, daemon=True)
    t.start()
    try:
        deadline = time.time() + 90
        while time.time() < deadline:
            if api.get(f"/api/v1/simulations/{fast}", headers=alice).json()["status"] in ("completed", "failed"):
                break
            time.sleep(0.5)
        assert api.get(f"/api/v1/simulations/{fast}", headers=alice).json()["status"] == "completed"
        with session_scope() as s:
            hb = s.get(WorkerHeartbeat, sup.id)
            assert hb is not None and hb.concurrency == 1
    finally:
        sup.stop_event.set()
        t.join(60)
    assert not t.is_alive()
    with session_scope() as s:
        assert s.get(WorkerHeartbeat, sup.id) is None  # removed on clean shutdown


def _wait_status(api, h, sid, timeout=90):
    deadline = time.time() + timeout
    while time.time() < deadline:
        d = api.get(f"/api/v1/simulations/{sid}", headers=h).json()
        if d["status"] in ("completed", "failed"):
            return d
        time.sleep(0.25)
    raise AssertionError(f"{sid} did not finish")


@pytest.mark.slow
def test_supervisor_kills_timed_out_and_crashed_children(api, alice, bob, monkeypatch):
    from studio.config import get_settings, reset_settings_cache
    from studio.jobs.worker import Supervisor

    monkeypatch.setenv("STUDIO_JOB_TIMEOUT_S", "5")
    monkeypatch.setenv("STUDIO_WORKER_POLL_INTERVAL_S", "0.2")
    monkeypatch.setenv("STUDIO_WORKER_HEARTBEAT_INTERVAL_S", "0.5")
    monkeypatch.setenv("STUDIO_SYNTHETIC_DELAY_S", "600")  # every job hangs in data loading
    reset_settings_cache()
    heartbeat()
    slow = api.post("/api/v1/simulations", json=BODY, headers=alice).json()["simulations"][0]["id"]
    sup = Supervisor(get_settings(), concurrency=1)
    t = threading.Thread(target=sup.run, kwargs={"max_seconds": 180}, daemon=True)
    t.start()
    try:
        d = _wait_status(api, alice, slow)
        assert d["status"] == "failed" and d["error_code"] == "timeout"
        # The child was replaced; kill the replacement while it holds a job -> worker_crashed.
        victim = api.post("/api/v1/simulations", json=BODY, headers=bob).json()["simulations"][0]["id"]
        deadline = time.time() + 60
        while api.get(f"/api/v1/simulations/{victim}", headers=bob).json()["status"] != "running":
            assert time.time() < deadline
            time.sleep(0.2)
        sup.slots[0].process.kill()
        d = _wait_status(api, bob, victim)
        assert d["status"] == "failed" and d["error_code"] == "worker_crashed"
        deadline = time.time() + 30
        while not (sup.slots[0].process and sup.slots[0].process.is_alive()):
            assert time.time() < deadline, "child was not respawned"
            time.sleep(0.2)
    finally:
        sup.stop_event.set()
        t.join(60)
    assert not t.is_alive()
