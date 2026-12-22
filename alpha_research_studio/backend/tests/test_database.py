"""Migrations match the models; SQLite pragmas; UTC timestamps."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text

from studio.db import Base, User, get_engine, new_session


def test_migrated_schema_matches_models(studio_env):
    with get_engine().connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], diff


def test_sqlite_pragmas(studio_env):
    with get_engine().connect() as conn:
        assert conn.exec_driver_sql("PRAGMA journal_mode").scalar().lower() == "wal"
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_datetimes_round_trip_as_utc(studio_env):
    with new_session() as s:
        s.add(User(provider="google", provider_sub="x", email="x@example.com"))
        s.commit()
        u = s.query(User).one()
        assert u.created_at.tzinfo is not None
        assert u.created_at.utcoffset().total_seconds() == 0


def test_naive_datetimes_are_rejected(studio_env):
    with new_session() as s:
        s.add(User(provider="google", provider_sub="y", email="y@example.com",
                   created_at=datetime(2026, 1, 1)))
        with pytest.raises(Exception):
            s.commit()


def test_alembic_version_recorded(studio_env):
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() is not None
    assert datetime.now(timezone.utc).tzinfo is not None
