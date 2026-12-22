# Migrating from SQLite to PostgreSQL

SQLite (WAL) is the supported database for the single-host MVP. PostgreSQL becomes necessary
when the API or the workers run on more than one host, or when write concurrency outgrows a
single SQLite writer.

The switch is **not** a one-line change. This document lists what is needed and what is already
prepared.

> **Status:** the PostgreSQL code paths below are written but **untested**. No PostgreSQL server
> was available during development. Every item in "Validate before switching" must pass on a
> real PostgreSQL first.

## Already prepared in the code

| Concern | SQLite (tested) | PostgreSQL (written, untested) |
| --- | --- | --- |
| Column types | portable SQLAlchemy types only: `String`, `Text`, `Integer`, `Float`, `Boolean`, `JSON`, `LargeBinary`, `DateTime(timezone=True)` via `UTCDateTime` | `json`, `bytea`, `timestamptz` |
| Timestamps | stored naive UTC and re-tagged as UTC on read | stored as `timestamptz`; read back converted to UTC |
| Serialising admission and writes | `BEGIN IMMEDIATE` (`immediate_transaction`) | `SELECT pg_advisory_xact_lock(0x53545544)` inside the transaction (same function) |
| Job claim | single writer under `BEGIN IMMEDIATE` | `SELECT … FOR UPDATE SKIP LOCKED` (`jobs/queue.py::claim_next`) |
| Connection pool | default | `pool_pre_ping=True, pool_size=5, max_overflow=5` per process |
| Driver | stdlib `sqlite3` | optional extra `postgres = ["psycopg[binary]>=3.1"]` |
| Backups | `studio.ops.db_backup` | **not supported** by that tool (it refuses non-SQLite URLs); use `pg_dump` |

## Steps

1. **Provision** PostgreSQL 14+, with a database and a role that owns it. Enable TLS if it is
   not on localhost.
2. **Install the driver** in the backend venv: `pip install -e '.[postgres]'`.
3. **Configure** `DATABASE_URL=postgresql+psycopg://studio:<password>@<host>:5432/studio`. It
   belongs in the service environment file and is never committed.
4. **Create the schema** by running the full Alembic history on the empty database:
   `alembic upgrade head`. Migration `0002` uses `batch_alter_table`, which on PostgreSQL
   runs as plain `ALTER TABLE`.
5. **Move the data.** With the services stopped:
   - Export each table from SQLite and import it in dependency order: `users`, `alphas`,
     `alpha_versions`, `simulations`, `simulation_results`, `job_metrics`, `compute_ledger`.
     Skip `worker_heartbeats`; it is rebuilt on start.
   - Use a script built on SQLAlchemy Core: read rows from the SQLite engine and insert them in
     batches into the PostgreSQL engine with the same `Base.metadata`. This keeps the type
     conversions (JSON, bytes, UTC) in one place. `pgloader` also works, but check its
     timestamp and JSON conversions.
   - Every primary key is an application-generated hex UUID string, so there are **no sequences
     to reset**.
   - Check that the row counts match for every table.
6. **Point both processes** (API and worker) at the new URL, then start them.
7. **Replace the backup job** with `pg_dump -Fc` plus `pg_restore` drills.

## Validate before switching (not yet done)

- [ ] Run the whole test suite against PostgreSQL. Extend the `studio_env` fixture so it can
      take a `DATABASE_URL` for a scratch database.
- [ ] `test_concurrent_submissions_respect_limits`: the advisory lock serialises admission.
- [ ] Two worker processes claiming from one queue never run the same job (`SKIP LOCKED`).
- [ ] `test_migrated_schema_matches_models` passes on PostgreSQL.
- [ ] Timestamps round-trip as UTC from a server whose `TimeZone` is not UTC.
- [ ] Account deletion cascades (`ON DELETE CASCADE` / `SET NULL`) behave the same.
- [ ] Pool size × process count stays below `max_connections`.

## Still single-instance after the switch

PostgreSQL removes the single-host database constraint, but not the **in-process rate limiter**
(see [RATE_LIMITING.md](RATE_LIMITING.md)). Before running more than one API process, replace
the limiter with a shared one as well.
