"""SQLite backup, verification and restore.

    python -m studio.ops.db_backup backup  [--dest DIR] [--keep 14]
    python -m studio.ops.db_backup verify  FILE
    python -m studio.ops.db_backup restore FILE --services-stopped

* ``backup`` uses SQLite's online backup API (``sqlite3.Connection.backup``): a consistent
  snapshot taken while the API and worker keep writing (WAL mode). The copy is checked with
  ``PRAGMA integrity_check`` and must contain ``alembic_version``. Old backups beyond
  ``--keep`` are deleted (only files this tool created: ``studio-YYYYmmddTHHMMSSZ.db``).
* ``restore`` refuses to run unless you confirm the API and worker are stopped. It moves the
  current database and its ``-wal``/``-shm`` files into ``pre-restore-<timestamp>/`` (never
  deletes them), copies the backup in place, and re-checks integrity. Then run
  ``alembic upgrade head`` and start the services.

PostgreSQL deployments use ``pg_dump``/``pg_restore`` instead (see POSTGRES_MIGRATION.md).
"""

from __future__ import annotations

import argparse
import re
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

NAME = re.compile(r"^studio-\d{8}T\d{6}Z\.db$")


class BackupError(RuntimeError):
    pass


def sqlite_path(database_url: str) -> Path:
    if not database_url.startswith("sqlite:///") or ":memory:" in database_url:
        raise BackupError("this tool handles file-based SQLite databases only (use pg_dump for PostgreSQL)")
    return Path(database_url.removeprefix("sqlite:///"))


def verify(path: Path) -> dict:
    if not path.is_file():
        raise BackupError(f"{path.name}: file not found")
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        result = con.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise BackupError(f"{path.name}: integrity check failed: {result}")
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "alembic_version" not in tables:
            raise BackupError(f"{path.name}: not a studio database (no alembic_version table)")
        version = con.execute("SELECT version_num FROM alembic_version").fetchone()
        counts = {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in sorted(tables) if t != "alembic_version"}
    finally:
        con.close()
    return {"file": path.name, "alembic_version": version[0] if version else None, "rows": counts}


def backup(db: Path, dest: Path, keep: int = 14, now: datetime | None = None) -> Path:
    if not db.is_file():
        raise BackupError("database file not found")
    dest.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    target = dest / f"studio-{stamp}.db"
    tmp = target.with_suffix(".db.partial")
    src = sqlite3.connect(db.as_posix(), timeout=30)
    try:
        out = sqlite3.connect(tmp.as_posix())
        try:
            src.backup(out, pages=1024, sleep=0.005)  # incremental: writers are not blocked for long
            # A self-contained single file (the copy inherits WAL mode; the app re-enables WAL on connect).
            out.execute("PRAGMA journal_mode=DELETE")
        finally:
            out.close()
    finally:
        src.close()
    try:
        verify(tmp)
    except BackupError:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(target)
    if keep > 0:
        ours = sorted(p for p in dest.iterdir() if NAME.match(p.name))
        for old in ours[:-keep]:
            old.unlink()
    return target


def restore(backup_file: Path, db: Path, now: datetime | None = None) -> Path | None:
    """Put ``backup_file`` in place of ``db``. Returns the folder holding the previous files."""
    verify(backup_file)
    moved_to = None
    existing = [p for p in (db, db.with_name(db.name + "-wal"), db.with_name(db.name + "-shm")) if p.exists()]
    if existing:
        stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
        moved_to = db.parent / f"pre-restore-{stamp}"
        moved_to.mkdir(parents=True, exist_ok=False)
        for p in existing:
            shutil.move(str(p), str(moved_to / p.name))
    db.parent.mkdir(parents=True, exist_ok=True)
    tmp = db.with_suffix(".restoring")
    shutil.copy2(backup_file, tmp)
    tmp.replace(db)
    verify(db)
    return moved_to


def main(argv: list[str] | None = None) -> int:
    from ..config import get_settings

    ap = argparse.ArgumentParser(prog="python -m studio.ops.db_backup", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup", help="online backup of the live database")
    b.add_argument("--dest", type=Path, default=None, help="backup folder (default <STUDIO_STORAGE_DIR>/backups)")
    b.add_argument("--keep", type=int, default=14, help="number of backups to keep (0 = keep all)")
    v = sub.add_parser("verify", help="integrity check of a backup file")
    v.add_argument("file", type=Path)
    r = sub.add_parser("restore", help="replace the database with a backup (services must be stopped)")
    r.add_argument("file", type=Path)
    r.add_argument("--services-stopped", action="store_true", help="confirm the API and the worker are stopped")
    args = ap.parse_args(argv)

    settings = get_settings()
    try:
        if args.cmd == "verify":
            print(verify(args.file))
            return 0
        db = sqlite_path(settings.resolved_database_url)
        if args.cmd == "backup":
            path = backup(db, args.dest or settings.storage_dir / "backups", args.keep)
            print(f"backup written: {path}")
            return 0
        if not args.services_stopped:
            print("refusing to restore: stop the API and the worker first, then pass --services-stopped", file=sys.stderr)
            return 2
        moved = restore(args.file, db)
        print(f"restored {args.file.name}" + (f"; previous files kept in {moved}" if moved else ""))
        print("next: alembic upgrade head, then start the API and the worker")
        return 0
    except BackupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
