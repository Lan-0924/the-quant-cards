# Backend deployment (FastAPI API + simulation worker)

The backend is **not** deployed on Vercel. It runs on a host that has the QuantCard repository
checkout and its research data. Nothing in this document has been carried out on a server. All
steps are manual and need the owner's review.

## Host requirements

| Requirement | Why |
| --- | --- |
| Linux (systemd), Python 3.12 | `RLIMIT_AS` memory caps work on POSIX only; the templates are systemd units |
| The repository checkout at the commit the studio was built against (it must contain `alpha_research_studio/`, `quantcards/`, `shared/`) | the engine is imported read-only from it (`QUANTCARD_REPO_ROOT`) |
| `research_data/cache/matrix/` (~18 GB: 205 `<feature>__1h__<agg>.parquet` matrices + 4 `membership__*.parquet`) | simulations read only these files; the studio never builds missing ones |
| RAM: see [CAPACITY_AND_LIMITS.md](CAPACITY_AND_LIMITS.md) (one worker child peaked at up to 4.75 GB in the benchmark; see BENCHMARK_REPORT.md) | worker concurrency is bounded by memory |
| Local disk for `STUDIO_STORAGE_DIR` (SQLite WAL) | WAL needs local shared memory |
| HTTPS endpoint reachable from Vercel | the Next.js proxy calls the API server-to-server |

**Chosen host: the `ml` research server** (owner decision, 2026-12-05). Its specific steps,
constraints and the read-only preflight script are in [DEPLOYMENT_ML.md](DEPLOYMENT_ML.md). Whether
it meets the requirements above is not yet verified.

**Do not disturb existing services.** Do not touch the paper-trading units
(`quantcard-paper.*`, `quantcard-dashboard.service`), their ports (e.g. 8730) or their
environment. Use a separate system user, separate units and a separate port (the templates use
8800).

## Install

```bash
# as the service user, inside the existing checkout (read-only for everything but the venv)
cd /srv/quantcard/alpha_research_studio/backend
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e .            # add '.[postgres]' only for PostgreSQL
```

`pip install -e .` writes `quantcard_alpha_research_studio.egg-info/` inside `backend/`, which is
gitignored. Nothing is installed into the repository root. pandas, numpy and pyarrow are pinned
to the research environment's versions, so simulations reproduce the published numbers.

## Configure

Create `/etc/quantcard-studio/backend.env` (mode 0600, owned by root, readable by the service).
Start from `alpha_research_studio/backend/.env.example`. The minimum for production:

```ini
STUDIO_ENV=production
STUDIO_API_KEY=<random, ≥32 chars, same value in Vercel>
STUDIO_IDENTITY_JWT_SECRET=<random, ≥32 chars, same value in Vercel>
STUDIO_STORAGE_DIR=/srv/quantcard-studio-data
QUANTCARD_REPO_ROOT=/srv/quantcard
QUANT_DATA_DIR=/srv/quantcard/research_data
STUDIO_WORKER_CONCURRENCY=<from the benchmark on this host>
STUDIO_JOB_MEMORY_LIMIT_MB=<per-child cap, see CAPACITY_AND_LIMITS.md>
```

Generate the secrets with, for example, `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

In production the backend refuses to start:
- without both secrets of at least 32 characters, or
- with `STUDIO_DATA_PROVIDER` other than `quantcard`.

It also rejects `dev` identities and does not serve `/docs`.

## Database

```bash
set -a; . /etc/quantcard-studio/backend.env; set +a
.venv/bin/alembic upgrade head
```

The backup, verify and restore procedures are in [DATABASE.md](DATABASE.md).

## Services

Templates are in `alpha_research_studio/deploy/systemd/`; review them, then install:

- `studio-api.service`: `uvicorn studio.main:app --host 127.0.0.1 --port 8800 --workers 1`.
  - **One process:** the rate limiter is in-process.
  - **No `--proxy-headers`:** the backend must not trust forwarded IP headers.
- `studio-worker.service`: `python -m studio.jobs.worker`.
  - Uses `KillMode=mixed`: SIGTERM stops claiming and lets running jobs finish (bounded by
    `STUDIO_JOB_TIMEOUT_S`).
  - Jobs that cannot finish are marked `worker_lost`.
- `studio-backup.timer`: daily online backup.

Start order: run the migration, start the worker (it writes the heartbeat that admission
requires), then start the API. Without a live worker heartbeat, submissions are refused
with `503 workers_offline`.

## TLS and exposure

- Put a TLS reverse proxy in front of `127.0.0.1:8800`. `deploy/Caddyfile.example` is a starting
  point. Expose only that HTTPS endpoint.
- Every route except `/health` requires `X-API-Key`. Requests without it get `401` before any
  other processing.
- **Optional:** restrict the firewall to Vercel's egress ranges, or use a private tunnel.
- `STUDIO_CORS_ORIGINS` can stay empty, because browsers never call the backend directly.

## Smoke test after deployment

```bash
curl -s https://studio-api.example.com/health
curl -s -H "X-API-Key: $STUDIO_API_KEY" https://studio-api.example.com/api/v1/status
curl -s -H "X-API-Key: $STUDIO_API_KEY" https://studio-api.example.com/api/v1/datasets/qc_binance_usdm_pv_1h | head -c 400
```

Then, through the website:
1. Sign in with Google.
2. Run the canonical example on U20.
3. Check that the result appears.
4. Run it again and check that the metrics are identical.

## Pre-public-launch gate

1. Run `scripts/benchmark.py` **on this host**, on all four universes.
2. Set `STUDIO_WORKER_CONCURRENCY`, `STUDIO_JOB_MEMORY_LIMIT_MB` and `STUDIO_MATRIX_CACHE_BYTES`
   from the measurements ([CAPACITY_AND_LIMITS.md](CAPACITY_AND_LIMITS.md)).
3. Configure edge rate limiting ([EDGE_RATE_LIMITING.md](EDGE_RATE_LIMITING.md)).
4. Run a backup and restore drill on the host.
