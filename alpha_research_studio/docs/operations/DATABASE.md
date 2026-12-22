# Database

The studio stores users, alphas, alpha versions, simulations, result series, job metrics,
worker heartbeats and the daily compute ledger in **SQLite**:

- **Location:** `<STUDIO_STORAGE_DIR>/studio.db`, or set `DATABASE_URL`.
- **Writers:** the API and the worker share the file.

It is the studio's own database. It holds no QuantCard data and is never placed in the
repository's `artifacts/` or `research_data/`.

## SQLite settings

Set on every connection (`studio/db/session.py`):

| Pragma | Value | Why |
| --- | --- | --- |
| `journal_mode` | `WAL` | readers never block the writer; API and worker run concurrently |
| `synchronous` | `NORMAL` | durable at checkpoints; standard pairing with WAL |
| `foreign_keys` | `ON` | cascades (user → alphas → versions) are enforced |
| `busy_timeout` | 15 000 ms | writers wait instead of failing on a short lock |

Transactions:

- **Read transactions** use plain `BEGIN`.
- **Write paths** (admission + job creation, job claim, completion, alpha writes, user creation)
  use `immediate_transaction()`, which issues `BEGIN IMMEDIATE`. The write lock is taken at the
  start, so concurrent submissions are serialised. This avoids SQLite's lock-upgrade failure
  ("database is locked"), where a reader cannot wait to become a writer. Tested with 12 threads
  submitting at once: the global queue limit is never exceeded.
- **Timestamps** are stored as UTC. Naive datetimes are rejected at bind time.

**Requirements:**

- **Local disk only.** The database must be on a local disk (not NFS/SMB), because WAL needs
  shared memory between processes on one host.
- **Same host.** The API and the worker must run on the same machine.

## Migrations (Alembic)

```bash
cd alpha_research_studio/backend
.venv/bin/alembic upgrade head        # apply (deployment step; the app never creates tables itself)
.venv/bin/alembic current            # show the applied revision
.venv/bin/alembic history
```

| Revision | Content |
| --- | --- |
| `0001` | initial schema |
| `0002` | `simulations.expression_id`, `simulations.n_symbols` |

`tests/test_database.py` migrates an empty database to `head` and compares it with the
SQLAlchemy models (`compare_metadata`). The test fails if a model change lacks a migration.

To add a migration:

1. Change the model.
2. Run `alembic revision --autogenerate -m "..."`.
3. Review the result. SQLite needs `batch_alter_table` for column changes.
4. Run the tests.

## Backup

`python -m studio.ops.db_backup backup [--dest DIR] [--keep 14]`

- **Online backup:** uses SQLite's online backup API (`sqlite3.Connection.backup`), so it is
  safe while the API and worker are writing. The page copy is incremental (1024 pages per step),
  so writers are blocked only briefly.
- **Single-file output:** each backup is converted to a rollback journal, so it is one
  self-contained file named `studio-YYYYmmddTHHMMSSZ.db`.
- **Verified before use:** each copy must pass `PRAGMA integrity_check` and contain
  `alembic_version`. Only then is it renamed into place; a failed copy is deleted.
- **Retention:** only the newest `--keep` files are kept. Only files matching the tool's naming
  pattern are ever deleted.
- **Default folder:** `<STUDIO_STORAGE_DIR>/backups`. Copy backups off the host as well.

Example systemd timer (template; review before use):

```ini
# /etc/systemd/system/studio-backup.service
[Service]
Type=oneshot
User=studio
WorkingDirectory=/srv/quantcard/alpha_research_studio/backend
EnvironmentFile=/etc/quantcard-studio/backend.env
ExecStart=/srv/quantcard/alpha_research_studio/backend/.venv/bin/python -m studio.ops.db_backup backup --keep 14

# /etc/systemd/system/studio-backup.timer
[Timer]
OnCalendar=*-*-* 03:15:00 UTC
Persistent=true
[Install]
WantedBy=timers.target
```

## Verify a backup

`python -m studio.ops.db_backup verify /path/studio-20261205T031500Z.db` prints the Alembic
revision and the row count per table.

## Restore

1. Stop the API and the worker, e.g. `systemctl stop studio-api studio-worker`.
2. Run `python -m studio.ops.db_backup restore /path/studio-<stamp>.db --services-stopped`:
   - The backup is verified first.
   - The current `studio.db`, `studio.db-wal` and `studio.db-shm` are **moved** into
     `pre-restore-<stamp>/` next to the database. They are never deleted.
   - The backup is copied into place and verified again.
3. Run `alembic upgrade head`, in case the backup predates a migration.
4. Start the worker, then the API.

The worker fails jobs that were `running` in the backup (`worker_lost`), so users can rerun
them.

**Restore drill:** `tests/test_backup.py` runs one automatically:
- It takes a backup while another thread keeps writing.
- It verifies the backup, then restores it.
- It checks the restored data and that the application can use the database afterwards.

## Size

- **Equity series:** each completed simulation stores one hourly equity series as compressed
  `.npz` (float32 values + int64 timestamps), about 5.5 bytes per bar (measured). The Train
  preset (37 224 bars) is about 200 KB, so 1 000 such simulations take about 200 MB.
- **Metrics:** per-job metrics and ledger rows are small.
- **Account deletion:** deleting an account deletes its simulations and series (cascade).

## PostgreSQL

See [POSTGRES_MIGRATION.md](POSTGRES_MIGRATION.md).
