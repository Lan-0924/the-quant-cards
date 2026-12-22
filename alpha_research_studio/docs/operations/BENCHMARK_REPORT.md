# Worker benchmark report

**Status: incomplete. This is a pre-launch gate that is still open.**

- **Cold stage:** 39 of its 40 jobs completed on the development machine on 2026-12-05.
- **Interrupted:** the run was stopped by the host environment (Claude Code's low-memory
  protection) during the last cold job, U100 / full period / `ts_corr(…, window=240)`.
- **Not run:** the sequential-stability stage (30 consecutive jobs in one child) and the
  parallel stage (2 concurrent children).

The benchmark must be run in full on the backend host before a public launch.

Raw data: [benchmark/local_cold_2026-12-05.txt](benchmark/local_cold_2026-12-05.txt).

## Method (`scripts/benchmark.py`)

- **Real execution path:** each job runs in a **freshly spawned** process (the same entry point as
  a worker child), so the first-load cost and the cache growth are measured cold.
- **What runs:** the job uses the real read-only QuantCard provider and the real runner
  (`Executor` → `backtest_alpha`) at 5 bps.
- **Measurements:**
  - Wall time.
  - Process CPU time (user + system).
  - Peak RSS, sampled every 50 ms by psutil and including the child's matrix cache (2 GiB budget).
  - Matrix-cache hits and misses.
- **Universes:** U20, U50, U80 and U100.
- **Periods:**
  - Train: 2022-01-01 → 2026-03-31, 37 224 bars (QuantCard's train window; the studio's Train
    preset was later set to end 2025-12-31, and the script now uses that).
  - Full: 2021-07-01 → 2026-09-29, 45 984 bars.
- **Expressions:**

  | Id | Expression | Distinct matrices loaded (incl. `close:last`) |
  | --- | --- | --- |
  | f1 | `rank(ts_mean(close, window=24))` | 1 |
  | f3 | 3 datafields | 3 |
  | f6 | 6 datafields | 6 |
  | long_window | `ts_corr(close, volume:sum, window=240)` | 2 |
  | canonical | `sub(signed_sqrt(upper_shadow_ratio:last), demean(body_ratio:last))` | 3 |

- **Cache check:** the matrix cache directory (file count, sizes and modification times) is
  compared before and after the run. Checked after the interruption against the snapshot taken
  before the studio's end-to-end runs: 209 files, none added or changed.

## Host

Windows 11, 16 logical / 12 physical CPUs, 15.7 GB RAM. About 7 GB was available at the start,
because other desktop applications were running. There was no swap pressure until the final
job.

## Results (cold, one job per fresh process)

Wall seconds / peak RSS in MB:

| Universe | Period | f1 | f3 | f6 | long_window | canonical |
| --- | --- | --- | --- | --- | --- | --- |
| U20 | train | 2.6 / 932 | 5.0 / 1842 | 6.8 / 2670 | 44.4 / 1781 | 3.0 / 1516 |
| U20 | full | 2.8 / 1032 | 4.4 / 2049 | 6.7 / 2990 | 66.0 / 2086 | 3.4 / 1724 |
| U50 | train | 4.5 / 1110 | 7.0 / 2119 | 9.6 / 3214 | 75.2 / 2413 | 3.2 / 1836 |
| U50 | full | 4.5 / 1448 | 7.1 / 2564 | 11.7 / 4025 | 122.2 / 3047 | 4.5 / 2188 |
| U80 | train | 4.4 / 1302 | 8.9 / 2411 | 12.2 / 3531 | 104.3 / 2903 | 4.8 / 2026 |
| U80 | full | 5.5 / 1653 | 8.2 / 2964 | 13.2 / 4489 | 159.8 / 3639 | 5.2 / 2451 |
| U100 | train | 4.0 / 1417 | 8.6 / 2389 | 12.9 / 3733 | 105.7 / 3071 | 4.5 / 2098 |
| U100 | full | 5.0 / 1886 | 8.5 / 3001 | 16.5 / 4749 | *not measured* | — |

**Observations:**

- **Typical jobs** take 2.5–16.5 s cold, including loading every matrix from parquet. Peak RSS
  grows with the number of distinct datafields (about +0.3–0.5 GB per extra matrix) and with the
  universe size and period length.
- **Highest measured peak:** **4.75 GB** (U100, full period, 6 datafields).
  - The per-child cache budget is 2 GiB (about 10 full matrices).
  - The rest is the evaluation working set: sliced panels, intermediate operator outputs, positions
    and PnL.
- **Long-window `ts_corr` is CPU-bound in the QuantCard operator.** It takes 44 s (U20 train) to
  160 s (U80 full), with CPU ≈ wall (single-threaded).
  - U100 full was not measured. Extrapolating from the trend it is likely around 160–200 s, close
    to the 300 s job timeout.
  - Heavier variants (two nested long-window correlations, U100, full period) can exceed the
    timeout; they then fail with `timeout`.
- **CPU per job:** CPU time is 1.0–1.8× wall time, because pyarrow, numpy and pandas are partly
  multi-threaded during parquet reads and some reductions. Plan on up to 2 cores per running job.

## Safe concurrency

The formula is in [CAPACITY_AND_LIMITS.md](CAPACITY_AND_LIMITS.md#choosing-the-worker-concurrency):

```text
per_child_peak   = 4749 MB (measured cold maximum; sequential stage not measured)
safe_concurrency = max(1, min(cpus − 1, floor((RAM − reserve) / per_child_peak)))
```

| Host | RAM used for the formula | Result |
| --- | --- | --- |
| This machine, by total RAM | 15.7 GB − 2 GB reserve | floor(13.7 / 4.75) = **2** |
| This machine, by memory actually free (~7 GB) | 7 GB − 2 GB | floor(5 / 4.75) = **1** |

The run itself was stopped for low memory on this machine. **The recommended value for this
machine is `STUDIO_WORKER_CONCURRENCY=1`.**

Provisional guidance for a dedicated Linux backend host, before its own benchmark:

| Host RAM | Concurrency | `STUDIO_JOB_MEMORY_LIMIT_MB` | `STUDIO_MIN_AVAILABLE_MEMORY_MB` |
| --- | --- | --- | --- |
| 16 GB | 2 | 6144 | 5120 |
| 32 GB | 5 | 6144 | 5120 |
| 64 GB | 10–12 (CPU-bound beyond that) | 6144 | 5120 |

These are **extrapolations**, not measurements. They assume no other memory-heavy service on the
host. The `ml` server also runs paper trading and research jobs, so it needs a measured value.

Two caveats on the per-child cap:

- **Unverified cap headroom:** `RLIMIT_AS` limits virtual address space, which is larger than RSS,
  so a cap of about 1.3× the measured peak is a starting point. It must be checked with the
  sequential stage on Linux, so that normal jobs are not killed.
- **No sequential evidence yet:** the sequential stage measures whether RSS stays bounded by the
  LRU over many jobs. Until it has run on the target host, keep a margin above `per_child_peak`.

## Re-running on the backend host (pre-launch gate)

```bash
cd alpha_research_studio/backend
# research_data must be present and readable; nothing else should be competing for memory
.venv/bin/python ../scripts/benchmark.py \
    --out ../docs/operations/benchmark/<host>_$(date -u +%Y%m%d).json \
    --sequential 30 --parallel 1,2,4
```

- **Incremental output:** the script writes its JSON after every job and stage, so an interrupted
  run keeps its measurements.
- **Duration:** the cold stage's job wall times alone sum to about 15 minutes here (plus process
  start-up); most of it is the long-window `ts_corr` jobs. The sequential and parallel stages add
  more.
- **Parallel stage:** run it only if the computed safe concurrency is at least the largest value
  passed to `--parallel`.

Afterwards:

1. Set `STUDIO_WORKER_CONCURRENCY` to the printed `safe_concurrency` (or lower).
2. Set `STUDIO_JOB_MEMORY_LIMIT_MB` a little above the measured per-child peak, and
   `STUDIO_MIN_AVAILABLE_MEMORY_MB` to at least one job's peak.
3. After launch, compare with `job_metrics` (`max(peak_rss_mb)`, `max(wall_seconds)`) from real
   traffic.
