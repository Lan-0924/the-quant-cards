# Capacity and limits

Every limit is an environment variable of the backend. Defaults are shown. `GET /api/v1/status`
publishes the current availability. When the studio refuses work, the UI shows "Simulation
service busy" (503) or "Limit reached" (429).

## Per-user quotas (HTTP 429)

| Variable | Default | Meaning |
| --- | --- | --- |
| `STUDIO_USER_MAX_RUNNING` | 1 | simulations of one user running at the same time |
| `STUDIO_USER_MAX_QUEUED` | 3 | waiting simulations per user. A submission is accepted while `queued + new ≤ max_queued + free running slots`, so a 4-universe batch fits an idle user |
| `STUDIO_USER_DAILY_LIMIT` | 50 | simulations submitted per UTC day (a batch counts each universe) |
| `STUDIO_USER_MAX_ALPHAS` | 500 | alphas in a library |
| `STUDIO_ALPHA_MAX_VERSIONS` | 200 | versions per alpha |

Request-rate limits are listed in [RATE_LIMITING.md](RATE_LIMITING.md).

## Global protection (HTTP 503 with `Retry-After`)

Admission is checked atomically with job creation, inside a write-locked transaction, so
concurrent submissions cannot overshoot a limit (tested with 12 threads).

| Code | Variable | Default | Condition |
| --- | --- | --- | --- |
| `workers_offline` | `STUDIO_WORKER_HEARTBEAT_STALE_S` | 60 s | no worker supervisor heartbeat newer than this |
| `overloaded` | `STUDIO_MIN_AVAILABLE_MEMORY_MB` | 1024 | host available memory (psutil) below this |
| `queue_full` | `STUDIO_GLOBAL_MAX_QUEUE` | 50 | pending jobs (all users) + new jobs would exceed this |
| `daily_capacity` | `STUDIO_GLOBAL_DAILY_JOB_LIMIT` | 2000 | jobs admitted today (UTC) + new jobs would exceed this |
| `daily_compute` | `STUDIO_GLOBAL_DAILY_COMPUTE_SECONDS` | 21600 (6 h) | worker wall-seconds recorded today reached this |

- **Retry-After:** `STUDIO_OVERLOAD_RETRY_AFTER_S` (60 s) for the first three codes; for the
  daily limits, the seconds until UTC midnight.
- **Expression limits:** these bound the cost of a single job.

  | Setting | Default |
  | --- | --- |
  | Expression length | 2000 characters |
  | Depth | 10 |
  | Nodes | 64 |
  | `window` | 5000 |
  | Request body | 64 KB |

## Worker

| Variable | Default | Meaning |
| --- | --- | --- |
| `STUDIO_WORKER_CONCURRENCY` | 1 | compute children (parallel simulations) |
| `STUDIO_JOB_TIMEOUT_S` | 300 | a job running longer is killed (`timeout`), and its child is respawned |
| `STUDIO_JOB_MEMORY_LIMIT_MB` | 0 (off) | per-child address-space cap (`RLIMIT_AS`, Linux only). A child that exceeds it fails the job (`out_of_memory` / `worker_crashed`) |
| `STUDIO_MATRIX_CACHE_BYTES` | 2 GiB | per-child LRU of full feature matrices (~214 MB each) |
| `STUDIO_WORKER_POLL_INTERVAL_S` | 1.0 | idle claim polling |
| `STUDIO_WORKER_HEARTBEAT_INTERVAL_S` | 5.0 | supervisor heartbeat |

The supervisor records each job's wall time, CPU time and peak RSS in `job_metrics`. Use them
to re-tune after launch:

```sql
SELECT date(finished_at), count(*), avg(wall_seconds), max(wall_seconds), max(peak_rss_mb)
FROM job_metrics GROUP BY 1 ORDER BY 1 DESC;
```

## Choosing the worker concurrency

```text
per_child_peak = max(peak RSS of any benchmark job, peak RSS in the sequential run)
                 (both include the child's matrix cache)
safe_concurrency = max(1, min(logical_cpus − 1,
                              floor((RAM_total − reserve) / per_child_peak)))
reserve = OS + API + database + page cache headroom (2 GB by default)
```

- **Memory cap:** set `STUDIO_JOB_MEMORY_LIMIT_MB` a little above `per_child_peak`, so a runaway
  job fails alone instead of starving the host.
- **Admission floor:** keep `STUDIO_MIN_AVAILABLE_MEMORY_MB` at least as large as one job's peak.
  Admission then stops accepting new work before the host swaps.
- **Smaller cache:** lowering `STUDIO_MATRIX_CACHE_BYTES` (e.g. 1 GiB) reduces `per_child_peak`
  at the cost of more parquet reads.

Measured values and the recommendation for this machine are in
[BENCHMARK_REPORT.md](BENCHMARK_REPORT.md).
