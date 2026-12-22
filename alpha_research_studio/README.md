# QuantCard Alpha Research Studio

A public web platform for researching cross-sectional crypto alphas on QuantCard's own
Binance USDT-M perpetuals dataset and backtest engine. Anyone can sign in with Google and:

- **write** alpha expressions in an editor with autocomplete, hover documentation and live
  validation (52 QuantCard operators, 34 datafields × aggregations);
- **simulate** them on the dynamic universes U20, U50, U80 and U100, over any period from
  2021-07-01 to 2026-09-29, with a chosen cost;
- **read** the four primary metrics (**Sharpe, Turnover, Fitness, MaxDD**) and the equity curve;
- **save, version, compare and revisit** their alphas and simulations. Each user's library and
  history are private.

## Layout

```text
alpha_research_studio/
├── frontend/     Next.js 16 + TypeScript + Tailwind (Vercel; Root Directory = this folder)
├── backend/      FastAPI API, simulation worker, SQLite/Alembic, tests (own venv)
├── scripts/      generate_docs.py (operator/datafield reference), benchmark.py (capacity)
├── deploy/       systemd and reverse-proxy templates (review before use)
├── docs/         architecture, methodology, API, operations, references, reports
└── data/         default local storage for the studio database (gitignored)
```

## Isolation contract

The studio lives entirely in this folder:

- Code from `quantcards/` and `shared/` is imported read-only through
  `backend/studio/quantcard/`.
- `research_data/` is only read, by a store that refuses to build or write cache files.
- Nothing outside `alpha_research_studio/` is modified.

`backend/tests/test_isolation.py` fails if any path outside this folder differs from `main`.

## Local development

Backend (Python 3.12):

```bash
cd alpha_research_studio/backend
python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"     # Linux/macOS: .venv/bin/...
cp .env.example .env            # set STUDIO_API_KEY and STUDIO_IDENTITY_JWT_SECRET
.venv/Scripts/alembic upgrade head
.venv/Scripts/uvicorn studio.main:app --port 8800 --workers 1
.venv/Scripts/python -m studio.jobs.worker              # second terminal
.venv/Scripts/python -m pytest                          # 150+ tests; data-dependent ones need research_data
```

Frontend (Node ≥ 20.9):

```bash
cd alpha_research_studio/frontend
npm ci
cp .env.example .env.local      # same two secrets; STUDIO_BACKEND_URL=http://127.0.0.1:8800; STUDIO_DEV_LOGIN=1
npm run dev                     # http://localhost:3000
npm test && npm run lint && npm run typecheck && npm run build
```

Without Google credentials, set `STUDIO_DEV_LOGIN=1` to use the local test identity. It is
ignored on Vercel and rejected by a production backend.

## Documentation

| Topic | Document |
| --- | --- |
| Architecture and trust boundaries | [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md) |
| How a simulation is computed; the four metrics | [docs/architecture/SIMULATION_METHODOLOGY.md](docs/architecture/SIMULATION_METHODOLOGY.md) |
| Universes | [docs/architecture/UNIVERSE_METHODOLOGY.md](docs/architecture/UNIVERSE_METHODOLOGY.md) |
| Existing system audit / data integration | [docs/architecture/](docs/architecture/) |
| Expression language | [docs/expression_language/EXPRESSION_SPECIFICATION.md](docs/expression_language/EXPRESSION_SPECIFICATION.md) |
| Operators / datafields (generated) | [docs/operators/OPERATORS.md](docs/operators/OPERATORS.md), [docs/datafields/DATAFIELDS.md](docs/datafields/DATAFIELDS.md) |
| HTTP API | [docs/API.md](docs/API.md) |
| Deployment | [frontend](docs/operations/DEPLOYMENT_FRONTEND.md), [backend](docs/operations/DEPLOYMENT_BACKEND.md) |
| Limits, capacity, benchmark | [CAPACITY_AND_LIMITS](docs/operations/CAPACITY_AND_LIMITS.md), [BENCHMARK_REPORT](docs/operations/BENCHMARK_REPORT.md), [RATE_LIMITING](docs/operations/RATE_LIMITING.md) |
| Database, backup/restore, PostgreSQL | [DATABASE](docs/operations/DATABASE.md), [POSTGRES_MIGRATION](docs/operations/POSTGRES_MIGRATION.md) |
| Test results | [docs/TESTING_REPORT.md](docs/TESTING_REPORT.md) |
| Known limitations and open decisions | [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) |

Results are simulated on historical data and are not investment advice.
