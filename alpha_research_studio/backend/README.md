# Studio backend

FastAPI API and simulation worker. Uses its own `pyproject.toml` and `.venv`; never the root ones.

| Package | Content |
| --- | --- |
| `studio/quantcard/` | the only code importing `quantcards`/`shared` (read-only provider, node conversion, operator catalogue) |
| `studio/expression/` | lexer/parser with spans, validator, canonical formatter (no `eval`) |
| `studio/registry/` | operator/datafield/universe documentation, validation context |
| `studio/simulation/` | settings, deterministic runner, result series, synthetic provider (tests) |
| `studio/jobs/` | DB queue and worker supervisor (`python -m studio.jobs.worker`) |
| `studio/services/` | admission control, quotas, users, dataset catalogue |
| `studio/api/` | routers under `/api/v1` |
| `studio/ops/` | `python -m studio.ops.db_backup backup\|verify\|restore` |
| `migrations/` | Alembic |
| `tests/` | pytest (`-m "not slow"` / `-m "not data"` to skip long or data-dependent tests) |

Run the API with exactly one process (`uvicorn studio.main:app --workers 1`). Writes go only
to `STUDIO_STORAGE_DIR` (or `DATABASE_URL`). See `../docs/operations/DEPLOYMENT_BACKEND.md`.
