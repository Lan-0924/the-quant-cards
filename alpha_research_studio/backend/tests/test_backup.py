"""Backup / restore drill on a live WAL database with concurrent writes."""

from __future__ import annotations

import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest


def _db_path():
    from studio.config import get_settings
    from studio.ops.db_backup import sqlite_path

    return sqlite_path(get_settings().resolved_database_url)


def _writer(stop: threading.Event, counter: list[int]) -> None:
    from studio.db import ComputeLedger, session_scope

    i = 0
    while not stop.is_set():
        with session_scope() as s:
            s.add(ComputeLedger(day=f"w{i:06d}", jobs_admitted=i, compute_seconds=0.0))
        i += 1
        counter[0] = i
        time.sleep(0.002)


def test_backup_during_writes_and_restore(studio_env, tmp_path):
    from studio.db import ComputeLedger, session_scope
    from studio.db.session import reset_engines
    from studio.ops.db_backup import backup, restore, verify

    db = _db_path()
    with session_scope() as s:
        s.add(ComputeLedger(day="before", jobs_admitted=7, compute_seconds=1.5))
    stop, counter = threading.Event(), [0]
    t = threading.Thread(target=_writer, args=(stop, counter))
    t.start()
    try:
        time.sleep(0.2)
        path = backup(db, tmp_path / "backups", keep=3)
        written_during = counter[0]
        time.sleep(0.1)
    finally:
        stop.set()
        t.join()
    assert counter[0] > written_during > 0  # writes continued during/after the backup
    info = verify(path)
    assert info["alembic_version"] is not None
    snap_rows = info["rows"]["compute_ledger"]
    assert 1 <= snap_rows <= counter[0] + 1

    # Restore drill: services stopped -> swap the file, previous files are kept aside.
    reset_engines()
    moved = restore(path, db)
    assert moved is not None and (moved / db.name).is_file()
    con = sqlite3.connect(db.as_posix())
    try:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("SELECT jobs_admitted FROM compute_ledger WHERE day='before'").fetchone()[0] == 7
        assert con.execute("SELECT COUNT(*) FROM compute_ledger").fetchone()[0] == snap_rows
    finally:
        con.close()
    # The restored database is usable by the application again.
    with session_scope() as s:
        assert s.get(ComputeLedger, "before").compute_seconds == 1.5


def test_retention_and_rejects(studio_env, tmp_path):
    from studio.ops.db_backup import BackupError, backup, sqlite_path, verify

    db = _db_path()
    base = datetime(2026, 12, 1, tzinfo=timezone.utc)
    dest = tmp_path / "b"
    dest.mkdir()
    (dest / "unrelated.db").write_bytes(b"keep me")
    for i in range(5):
        backup(db, dest, keep=2, now=base + timedelta(hours=i))
    names = sorted(p.name for p in dest.iterdir())
    assert names == ["studio-20261201T030000Z.db", "studio-20261201T040000Z.db", "unrelated.db"]

    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database" * 100)
    with pytest.raises((BackupError, sqlite3.DatabaseError)):
        verify(bad)
    empty = tmp_path / "empty.db"
    sqlite3.connect(empty.as_posix()).close()
    with pytest.raises(BackupError, match="alembic_version"):
        verify(empty)
    with pytest.raises(BackupError):
        sqlite_path("postgresql+psycopg://u@h/db")


def test_cli_restore_requires_confirmation(studio_env, tmp_path, capsys):
    from studio.ops.db_backup import main

    assert main(["backup", "--dest", str(tmp_path / "b")]) == 0
    (f,) = list((tmp_path / "b").iterdir())
    assert main(["verify", str(f)]) == 0
    assert main(["restore", str(f)]) == 2
    assert "--services-stopped" in capsys.readouterr().err
