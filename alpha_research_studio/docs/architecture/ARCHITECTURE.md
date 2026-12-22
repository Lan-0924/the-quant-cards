# Architecture

QuantCard Alpha Research Studio is a public web application. Anyone signs in with Google and
can then:

- write cross-sectional alpha expressions,
- validate and simulate them on QuantCard's Binance USDT-M hourly dataset,
- save, version and compare them.

The product lives entirely in `alpha_research_studio/`. It reuses the QuantCard research code
read-only.

```text
Browser
  │  HTTPS (same origin only)
  ▼
Next.js app on Vercel  (frontend/)
  ├─ Auth.js v5 + Google: JWT session in an encrypted cookie (no auth database)
  ├─ Server components: docs and dataset pages (public backend reads, cached)
  └─ /api/studio/[...path]  server-side proxy
        • checks the Origin header on POST/PATCH/DELETE (CSRF)
        • drops cookies, auth headers and any client-sent X-Studio-* headers
        • adds X-API-Key (shared secret) and X-Studio-Client-IP
        • for a signed-in user, mints a 60 s HS256 identity JWT (X-Studio-Identity)
  │  HTTPS
  ▼
FastAPI backend  (backend/studio, one uvicorn process: --workers 1)
  ├─ proxy-key check on every route except /health
  ├─ identity JWT check → user (auto-created on first sign-in)
  ├─ rate limiter (in-process token buckets)
  ├─ expression parser + validator (no eval; recursive descent over a fixed grammar)
  ├─ registry: operators (live QuantCard registry + docstrings), datafields, universes
  ├─ admission control (per-user quotas, global queue/compute limits, overload)
  └─ SQLite (WAL) via SQLAlchemy 2 + Alembic   ◄──────────┐
                                                           │ DB-backed queue
Simulation worker  (python -m studio.jobs.worker)          │
  ├─ supervisor: heartbeat, timeouts, crash detection, respawn, orphan recovery
  └─ N spawned children ─ claim job ─► runner ─► QuantCard engine ─► store result
                              │
                              └─ read-only provider ─► research_data/cache/matrix/*.parquet
```

## Components

| Path | Role |
| --- | --- |
| `frontend/src/app` | Pages: overview, editor, docs, dataset explorer, library, history, results, compare, account, sign-in |
| `frontend/src/app/api/studio/[...path]/route.ts` | The only route the browser uses to reach the backend |
| `frontend/src/lib/server/*` | Server-only code: env, identity JWT, header forwarding, account sync |
| `backend/studio/quantcard/` | **The only package that imports repository code** (`quantcards`, `shared`) |
| `backend/studio/expression/` | Lexer/parser (spans), validator, canonical formatter |
| `backend/studio/registry/` | Operator/datafield/universe documentation and the validation context |
| `backend/studio/simulation/` | Settings model, deterministic runner, result-series encoding, synthetic provider |
| `backend/studio/jobs/` | Queue (claim, complete, fail, orphan recovery) and the worker supervisor |
| `backend/studio/services/` | Admission, quotas, users, dataset catalogue |
| `backend/studio/api/` | HTTP routers (`/api/v1/...`) |
| `backend/studio/ops/` | Database backup, verify and restore |
| `backend/migrations/` | Alembic revisions |
| `scripts/` | `generate_docs.py` (operator/datafield reference), `benchmark.py` (capacity) |

## Repository reuse (read-only)

`studio/quantcard/bootstrap.py` puts `QUANTCARD_REPO_ROOT` on `sys.path` and disables bytecode
writing. Nothing is installed into the repository. The studio uses:

- `quantcards.operators.get_operators()`: the 52 operators, their signatures and docstrings.
- `quantcards.autoalpha.ast_nodes` and `Executor`: expressions are converted to QuantCard nodes.
  `to_string()` must equal the studio's canonical form, which is asserted for every conversion.
- `quantcards.backtest.engine.backtest_alpha` with `BacktestConfig(8760, lag 1, cost_bps, min_names 3)`.
  It produces positions, PnL, costs and the four metrics.
- `shared.data.matrix.MatrixStore.load_universe_matrix` (inherited unchanged). A studio subclass
  replaces the two methods that could *write* cache files with versions that raise.
- `shared.data.returns.bar_returns_from_close`.

Studio code never reimplements a metric or an operator.

## Data flow of one simulation

1. `POST /api/v1/simulations` validates the expression and settings. Inside one write-locked
   transaction, admission is checked, one `simulations` row per universe is inserted (`pending`)
   and the day's admitted-job count is updated.
2. A worker child claims the oldest pending job atomically and runs `run_simulation`.
3. The runner re-validates the expression and converts it to QuantCard nodes, then:
   - loads the universe-masked matrices for every leaf plus `close:last`
   - evaluates the alpha
   - backtests it
   - returns Sharpe, Turnover, Fitness, MaxDD, the hourly equity curve, the bar count, the first
     and last bar, the asset count and a data fingerprint
4. The worker stores the metrics on the row, plus a compact `.npz` equity series (no pickle) and
   the resource usage in `job_metrics`. Wall time is added to the day's compute ledger.
5. The browser polls `GET /simulations/{id}` and then fetches `/result?resolution=1h|1d`.

## Trust boundaries

- The browser never sees the backend URL, the API key or the identity secret.
- The backend trusts only requests carrying the proxy key, and identity only from a valid
  identity JWT. It reads the client IP only from `X-Studio-Client-IP` on key-authenticated
  requests and ignores `X-Forwarded-For`.
- Every user-data query is scoped by `user_id`. Another user's object answers 404.
- Responses carry derived results and metadata only: no raw prices, no feature matrices, no
  server paths.

## Related documents

- [SIMULATION_METHODOLOGY.md](SIMULATION_METHODOLOGY.md)
- [UNIVERSE_METHODOLOGY.md](UNIVERSE_METHODOLOGY.md)
- [DATA_INTEGRATION.md](DATA_INTEGRATION.md)
- [EXISTING_SYSTEM_AUDIT.md](EXISTING_SYSTEM_AUDIT.md)
- [../API.md](../API.md)
- [../operations/](../operations/)
