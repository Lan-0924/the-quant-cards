# Known limitations and unresolved decisions

## Not verified

| Item | Status |
| --- | --- |
| **In-browser UI** (Monaco autocomplete, hover, markers, Ctrl+Enter; Plotly zoom and hover) | Not checked in a real browser. The Claude-in-Chrome extension could not load `localhost`/`127.0.0.1` in this environment. Covered instead by unit tests of the language helpers and components (vitest/jsdom), by server-rendered HTML checks, and by HTTP end-to-end runs through the Next.js proxy. **A manual click-through is still needed.** |
| **Google sign-in** | No OAuth client exists yet. Covered by unit tests of the `signIn` callback (verified e-mail required), identity JWT and account sync, with mocks. End-to-end runs used the local test identity (`STUDIO_DEV_LOGIN`). |
| **Deployment** | Nothing was deployed: no Vercel project and no backend host. The steps are documented and the templates are in `deploy/`. |
| **Capacity benchmark** | Incomplete: on the development machine (Windows 11, 16 logical CPUs, 15.7 GB RAM, about 7 GB free) 39 of 40 cold jobs ran; the run was then stopped for low host memory, before the sequential-stability and parallel stages. It must be run in full on the backend host before launch ([BENCHMARK_REPORT](operations/BENCHMARK_REPORT.md)). |
| **PostgreSQL** | The code paths exist but are untested ([POSTGRES_MIGRATION](operations/POSTGRES_MIGRATION.md)). |
| **Per-child memory cap** | `STUDIO_JOB_MEMORY_LIMIT_MB` (`RLIMIT_AS`) works on Linux only. On Windows it is logged as not enforceable and never ran. |

## Design limitations (accepted for the MVP)

- **Single instance.**
  - The rate limiter is in-process, so the API runs as one uvicorn process on one host.
  - SQLite needs the API and the worker on the same host.
  - See [RATE_LIMITING](operations/RATE_LIMITING.md) and [DATABASE](operations/DATABASE.md).
- **Abuse resistance.** Any Google account can sign in. Per-user quotas, rate limits and global
  limits cap the damage, but nothing stops one person from using many accounts. Edge rate limiting
  and manual account disabling are the controls.
- **Worker memory.** A child caches **full** feature matrices: about 214 MB per `feature:agg`
  file, all 530 symbols and all of 2021–2026. It slices them per job. One job's peak RSS was measured at
  0.9–4.75 GB, depending on the number of distinct datafields and the period. This caps concurrency
  on small hosts. Reading only the needed rows and columns would cut memory, but would have to keep
  bit-identical results (parity tests).
- **Slow operators.** Some QuantCard time-series operators are slow on long windows; for example
  `ts_corr(…, window=240)` takes 44 s (U20, Train) to 160 s (U80, full period) (benchmark).
  - A job is killed after `STUDIO_JOB_TIMEOUT_S` (300 s). Very heavy expressions on U100 over the
    full period can hit that limit.
  - The studio does not change QuantCard operators.
- **Daily compute budget.** The budget counts worker **wall** seconds, not CPU seconds.
- **No warm-up.** Time-series windows start filling at the first bar of the chosen period
  (QuantCard convention). Early bars of long-window expressions are NaN.
- **Period end.** A period ends at `end 23:00 UTC` (whole days). QuantCard's stored pool used
  `end 00:00`, so a studio run over the pool's dates differs slightly from the stored pool values
  ([SIMULATION_METHODOLOGY](architecture/SIMULATION_METHODOLOGY.md#period-boundaries)).
- **Studio split ≠ QuantCard split.** Studio presets: Train 2022-01-01 → 2025-12-31, Test
  2026-01-01 → 2026-09-29. QuantCard's research split is Train → 2026-03-31, hold-out from
  2026-04-01. Neither studio preset reproduces the stored pool values.
- **Cancellation.** Only queued simulations can be cancelled. A running job finishes or times out.
- **No saved comparisons and no sharing.** Comparisons are computed on demand from 2–8
  simulations. Everything is private to its owner.
- **Search.** Library search and the history `universe` filter run in Python over the user's own
  rows. This is fine for per-user scale (quotas cap it), but not indexed.
- **Static dataset.** Coverage ends 2026-09-29. The studio has no data-update pipeline; it reads
  whatever the QuantCard cache holds, and the data fingerprint on each result records which files
  were used.
- **Account deletion** is immediate and permanent: there is no grace period and no e-mail.

## Research caveats shown to users only indirectly

- **Pool expressions are in-sample up to 2026-03-31.** The published pool alphas were mined on
  2022-01-01 → 2026-03-31, which covers the studio Train preset and the first three months of the
  studio Test preset. They look strong there and much weaker afterwards. In the end-to-end run the
  canonical example had a positive Sharpe on 2022-01-01 → 2026-03-31 and a negative one on
  2026-04-01 → 2026-09-29 at 5 bps.
- **No multiple-testing correction.** Many users iterating on the same data will find spurious
  alphas. The studio reports raw backtest metrics only.

## Owner decisions (2026-12-05)

| Question | Decision | Where it is implemented / documented |
| --- | --- | --- |
| Backend host | the `ml` research server | [DEPLOYMENT_ML](operations/DEPLOYMENT_ML.md); not yet carried out |
| Binance market-data terms | public display of derived metrics and equity curves is acceptable | no change needed; raw prices and features are still never exposed |
| Test period | studio Test preset starts 2026-01-01 (differs from QuantCard's hold-out); Train ends 2025-12-31 | `backend/studio/simulation/settings.py`, `frontend/src/lib/simulation/settings.ts`, [SIMULATION_METHODOLOGY](architecture/SIMULATION_METHODOLOGY.md) |
| Edge rate limiting | Vercel Firewall (WAF) rate-limit rules | [EDGE_RATE_LIMITING](operations/EDGE_RATE_LIMITING.md); to be created in the Vercel dashboard |

## Still open

1. **Google OAuth client and domain.** Create the client and set the redirect URI
   ([DEPLOYMENT_FRONTEND](operations/DEPLOYMENT_FRONTEND.md)).
2. **`ml` readiness.** Run `deploy/ml/preflight.sh` there: matrix cache present (about 18 GB),
   enough free RAM next to paper trading, and a way to expose the API to Vercel (tunnel or
   reverse proxy).
3. **Final capacity settings.** Worker concurrency, per-child memory cap and cache budget come
   from the benchmark run on `ml`.
