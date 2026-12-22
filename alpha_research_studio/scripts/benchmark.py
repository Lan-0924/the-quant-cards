"""Pre-launch capacity benchmark of the simulation worker on the real QuantCard dataset.

Runs simulations in spawned child processes that are set up exactly like worker children
(``QuantCardProvider`` with the configured matrix-cache budget, the studio validator and the
QuantCard engine) and records, per job: wall time, process CPU time (user+sys), peak RSS
(sampled every 50 ms) and matrix-cache hits/misses.

Stages
  cold        every (universe x expression x period) in a fresh child: worst-case latency/RAM
  sequential  N mixed jobs in ONE child: RSS after each job (memory stability vs. the LRU budget)
  parallel    K children at once, each running the same heavy job list: throughput and the
              host's available-memory floor under concurrency

The data cache is opened read-only; the script verifies that no file in it changed.

    backend/.venv/Scripts/python scripts/benchmark.py --out docs/operations/benchmark/local.json
    python scripts/benchmark.py --quick            # smoke run (U20, one period)
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import platform
import random
import statistics
import sys
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path

STUDIO_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = STUDIO_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
sys.dont_write_bytecode = True

EXPRESSIONS = {
    "f1": "rank(ts_mean(close, window=24))",
    "f3": "sub(rank(ts_zscore(volume:sum, window=48)), rank(mul(order_imbalance:mean, intrabar_volatility:mean)))",
    "f6": (
        "sub(add(rank(volume:sum), rank(order_imbalance:mean)), add(add(rank(intrabar_volatility:mean), "
        "rank(body_ratio:last)), add(rank(taker_buy_ratio:mean), rank(true_range:max))))"
    ),
    "long_window": "ts_corr(close, volume:sum, window=240)",
    "canonical": "sub(signed_sqrt(upper_shadow_ratio:last), demean(body_ratio:last))",
}
PERIODS = {"train": ("2022-01-01", "2025-12-31"), "full": ("2021-07-01", "2026-09-29")}
UNIVERSES = ["U20", "U50", "U80", "U100"]


# --------------------------------------------------------------------------------------------
# Child process
# --------------------------------------------------------------------------------------------


def _child(jobs: list[dict], cache_bytes: int | None, conn) -> None:  # runs in a spawned process
    sys.dont_write_bytecode = True
    import gc

    import psutil

    from studio.jobs.worker import PeakRssSampler
    from studio.quantcard.provider import QuantCardProvider
    from studio.registry.service import validation_context
    from studio.simulation.runner import run_simulation
    from studio.simulation.settings import period_bounds

    proc = psutil.Process()
    t_setup = time.perf_counter()
    provider = QuantCardProvider(cache_bytes=cache_bytes)
    ctx = validation_context()
    rows = [{"setup_seconds": time.perf_counter() - t_setup, "rss_mb_idle": proc.memory_info().rss / 2**20}]
    for job in jobs:
        lo, hi = period_bounds(date.fromisoformat(job["start"]), date.fromisoformat(job["end"]))
        sampler = PeakRssSampler()
        h0, m0 = provider.cache.hits, provider.cache.misses
        cpu0 = sampler.cpu_seconds()
        t0 = time.perf_counter()
        error = None
        with sampler:
            try:
                r = run_simulation(job["expression"], universe=job["universe"], start=lo, end=hi, cost_bps=0, provider=provider, ctx=ctx)
                sharpe, periods = r.sharpe, r.periods
                del r
            except Exception as exc:  # noqa: BLE001 - reported
                error, sharpe, periods = repr(exc), None, None
        wall = time.perf_counter() - t0
        gc.collect()
        rows.append(
            {
                **job,
                "wall_seconds": wall,
                "cpu_seconds": sampler.cpu_seconds() - cpu0,
                "peak_rss_mb": sampler.peak_mb,
                "rss_after_mb": proc.memory_info().rss / 2**20,
                "cache_hits": provider.cache.hits - h0,
                "cache_misses": provider.cache.misses - m0,
                "cache_mb": provider.cache.size_bytes / 2**20,
                "sharpe": sharpe,
                "periods": periods,
                "error": error,
            }
        )
    conn.send(rows)
    conn.close()


def run_in_child(jobs: list[dict], cache_bytes: int | None) -> list[dict]:
    ctx = mp.get_context("spawn")
    parent, child = ctx.Pipe(duplex=False)
    p = ctx.Process(target=_child, args=(jobs, cache_bytes, child))
    p.start()
    child.close()
    rows = parent.recv()
    p.join()
    return rows


def job(universe: str, expr_key: str, period: str) -> dict:
    start, end = PERIODS[period]
    return {"universe": universe, "expr": expr_key, "expression": EXPRESSIONS[expr_key], "period": period, "start": start, "end": end}


# --------------------------------------------------------------------------------------------
# Stages
# --------------------------------------------------------------------------------------------


def stage_cold(universes, periods, cache_bytes, save=lambda: None, out: list[dict] | None = None) -> list[dict]:
    out = [] if out is None else out
    for u in universes:
        for p in periods:
            for e in EXPRESSIONS:
                rows = run_in_child([job(u, e, p)], cache_bytes)
                out.append({**rows[1], "setup_seconds": rows[0]["setup_seconds"], "rss_mb_idle": rows[0]["rss_mb_idle"]})
                r = out[-1]
                print(f"cold {u:5} {p:5} {e:12} wall {r['wall_seconds']:6.2f}s cpu {r['cpu_seconds']:6.2f}s peak {r['peak_rss_mb']:7.0f} MB", flush=True)
                save()
    return out


def stage_sequential(n: int, universes, periods, cache_bytes, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    jobs = [job(rng.choice(universes), rng.choice(list(EXPRESSIONS)), rng.choice(periods)) for _ in range(n)]
    rows = run_in_child(jobs, cache_bytes)
    for i, r in enumerate(rows[1:], 1):
        print(
            f"seq {i:3} {r['universe']:5} {r['period']:5} {r['expr']:12} wall {r['wall_seconds']:6.2f}s "
            f"rss after {r['rss_after_mb']:7.0f} MB cache {r['cache_mb']:6.0f} MB hits {r['cache_hits']} misses {r['cache_misses']}",
            flush=True,
        )
    return rows


def stage_parallel(k: int, jobs: list[dict], cache_bytes) -> dict:
    import psutil

    floor = [psutil.virtual_memory().available]
    stop = threading.Event()

    def watch():
        while not stop.wait(0.1):
            floor[0] = min(floor[0], psutil.virtual_memory().available)

    w = threading.Thread(target=watch, daemon=True)
    w.start()
    before = psutil.virtual_memory().available
    t0 = time.perf_counter()
    results: list[list[dict]] = [None] * k  # type: ignore[list-item]

    def one(i):
        results[i] = run_in_child(jobs, cache_bytes)

    threads = [threading.Thread(target=one, args=(i,)) for i in range(k)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - t0
    stop.set()
    w.join()
    peaks = [max(r["peak_rss_mb"] for r in rows[1:]) for rows in results]
    out = {
        "children": k,
        "jobs_per_child": len(jobs),
        "total_jobs": k * len(jobs),
        "wall_seconds": wall,
        "jobs_per_minute": 60 * k * len(jobs) / wall,
        "mean_job_wall_seconds": statistics.mean(r["wall_seconds"] for rows in results for r in rows[1:]),
        "max_child_peak_rss_mb": max(peaks),
        "sum_child_peak_rss_mb": sum(peaks),
        "available_mb_before": before / 2**20,
        "available_mb_floor": floor[0] / 2**20,
    }
    print(
        f"parallel k={k}: {out['total_jobs']} jobs in {wall:.1f}s ({out['jobs_per_minute']:.1f}/min), "
        f"mean job {out['mean_job_wall_seconds']:.2f}s, sum peak RSS {out['sum_child_peak_rss_mb']:.0f} MB, "
        f"available floor {out['available_mb_floor']:.0f} MB",
        flush=True,
    )
    return out


# --------------------------------------------------------------------------------------------


def snapshot(directory: Path) -> dict[str, tuple[int, int]]:
    return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in directory.iterdir()}


def pct(values: list[float], q: float) -> float:
    values = sorted(values)
    if not values:
        return float("nan")
    k = (len(values) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def summarize(cold: list[dict]) -> dict:
    out = {}
    for u in sorted({r["universe"] for r in cold}, key=lambda s: int(s[1:])):
        rs = [r for r in cold if r["universe"] == u and not r["error"]]
        out[u] = {
            "jobs": len(rs),
            "wall_p50": pct([r["wall_seconds"] for r in rs], 0.5),
            "wall_p95": pct([r["wall_seconds"] for r in rs], 0.95),
            "wall_max": max(r["wall_seconds"] for r in rs),
            "cpu_p95": pct([r["cpu_seconds"] for r in rs], 0.95),
            "peak_rss_p50_mb": pct([r["peak_rss_mb"] for r in rs], 0.5),
            "peak_rss_p95_mb": pct([r["peak_rss_mb"] for r in rs], 0.95),
            "peak_rss_max_mb": max(r["peak_rss_mb"] for r in rs),
        }
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=STUDIO_DIR / "docs" / "operations" / "benchmark" / "benchmark.json")
    ap.add_argument("--quick", action="store_true", help="smoke run: U20 only, train period, short sequential run")
    ap.add_argument("--sequential", type=int, default=30)
    ap.add_argument("--parallel", default="1,2,4", help="comma-separated child counts for the parallel stage ('' to skip)")
    ap.add_argument("--cache-bytes", type=int, default=None, help="matrix-cache budget per child (default STUDIO_MATRIX_CACHE_BYTES)")
    ap.add_argument("--reserve-mb", type=int, default=2048, help="RAM kept for OS, API, database (capacity formula)")
    args = ap.parse_args(argv)

    import psutil

    from studio.config import get_settings
    from studio.quantcard.bootstrap import repo_commit

    settings = get_settings()
    cache_bytes = settings.matrix_cache_bytes if args.cache_bytes is None else args.cache_bytes
    universes = ["U20"] if args.quick else UNIVERSES
    periods = ["train"] if args.quick else list(PERIODS)
    cache_dir = settings.matrix_cache_dir
    before = snapshot(cache_dir)

    vm = psutil.virtual_memory()
    report: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "logical_cpus": os.cpu_count(),
            "physical_cpus": psutil.cpu_count(logical=False),
            "ram_total_mb": vm.total / 2**20,
            "ram_available_mb_at_start": vm.available / 2**20,
            "python": platform.python_version(),
        },
        "repo_commit": repo_commit(),
        "matrix_cache_budget_mb": cache_bytes / 2**20,
        "expressions": EXPRESSIONS,
        "periods": PERIODS,
    }
    t0 = time.perf_counter()
    args.out.parent.mkdir(parents=True, exist_ok=True)

    def save() -> None:
        # Written after every job/stage, so an interrupted run keeps what it measured.
        report["elapsed_seconds"] = time.perf_counter() - t0
        args.out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    report["cold"] = []
    stage_cold(universes, periods, cache_bytes, save, report["cold"])
    report["cold_summary"] = summarize(report["cold"])
    save()
    seq = stage_sequential(5 if args.quick else args.sequential, universes, periods, cache_bytes)
    report["sequential"] = {"setup": seq[0], "jobs": seq[1:]}
    save()
    heavy = [job(u, "f6", periods[-1]) for u in reversed(universes)]
    report["parallel"] = []
    for k in [int(k) for k in args.parallel.split(",") if k.strip()]:
        report["parallel"].append(stage_parallel(k, heavy, cache_bytes))
        save()
    report["elapsed_seconds"] = time.perf_counter() - t0

    # Capacity: one child holds at most max(cold peak, sequential peak incl. its cache).
    seq_jobs = report["sequential"]["jobs"]
    per_child = max(
        max(r["peak_rss_mb"] for r in report["cold"]),
        max(r["peak_rss_mb"] for r in seq_jobs),
    )
    ram = vm.total / 2**20
    by_ram = int((ram - args.reserve_mb) // per_child)
    by_cpu = max(1, (os.cpu_count() or 2) - 1)
    report["capacity"] = {
        "per_child_peak_mb": per_child,
        "reserve_mb": args.reserve_mb,
        "max_children_by_ram": by_ram,
        "max_children_by_cpu": by_cpu,
        "safe_concurrency": max(1, min(by_ram, by_cpu)),
        "formula": "min(logical_cpus - 1, floor((ram_total - reserve) / per_child_peak)), at least 1",
        "sequential_rss_growth_mb": seq_jobs[-1]["rss_after_mb"] - min(r["rss_after_mb"] for r in seq_jobs[: max(1, len(seq_jobs) // 3)]),
    }
    report["data_cache_unchanged"] = snapshot(cache_dir) == before
    report["errors"] = [r for r in report["cold"] + seq_jobs if r.get("error")]
    save()
    print(json.dumps({"capacity": report["capacity"], "cold_summary": report["cold_summary"], "data_cache_unchanged": report["data_cache_unchanged"], "errors": len(report["errors"])}, indent=2))
    print(f"written {args.out}")
    return 0 if report["data_cache_unchanged"] and not report["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
