"""Engine and session management."""

from __future__ import annotations

import contextvars
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from ..config import get_settings

#: When set, the next SQLite BEGIN on this thread/task is ``BEGIN IMMEDIATE``.
_BEGIN_IMMEDIATE: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "studio_begin_immediate", default=False
)

#: Advisory lock key used for admission control on PostgreSQL.
_PG_ADMISSION_LOCK_KEY = 0x5354_5544  # "STUD"


def _configure_sqlite(engine: Engine) -> None:
    """SQLAlchemy's documented recipe for correct SQLite transactions, plus WAL pragmas."""

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _record):  # noqa: ANN001
        # Disable pysqlite's own implicit BEGIN handling; SQLAlchemy emits BEGIN below.
        dbapi_conn.isolation_level = None
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA busy_timeout=15000")
        cur.close()

    @event.listens_for(engine, "begin")
    def _on_begin(conn):  # noqa: ANN001
        conn.exec_driver_sql("BEGIN IMMEDIATE" if _BEGIN_IMMEDIATE.get() else "BEGIN")


def build_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        if url.startswith("sqlite:///") and ":memory:" not in url:
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
        _configure_sqlite(engine)
        return engine
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


_engines: dict[str, Engine] = {}
_engines_lock = threading.Lock()


def get_engine() -> Engine:
    url = get_settings().resolved_database_url
    with _engines_lock:
        engine = _engines.get(url)
        if engine is None:
            engine = build_engine(url)
            _engines[url] = engine
        return engine


def reset_engines() -> None:
    """Dispose every engine (tests, and the worker after fork/spawn)."""
    with _engines_lock:
        for engine in _engines.values():
            engine.dispose()
        _engines.clear()


def new_session() -> Session:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)()


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    session = new_session()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    session = new_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def immediate_transaction(session: Session) -> Iterator[Session]:
    """Run the block in a transaction that holds the write lock from its first statement.

    SQLite: ``BEGIN IMMEDIATE`` serialises concurrent admission checks (one writer).
    PostgreSQL: a transaction-scoped advisory lock gives the same serialisation.
    The transaction is committed on success and rolled back on error.
    """
    if session.in_transaction():
        session.commit()
    token = _BEGIN_IMMEDIATE.set(True)
    try:
        session.connection()  # starts the transaction (BEGIN IMMEDIATE on SQLite)
    finally:
        _BEGIN_IMMEDIATE.reset(token)
    if session.get_bind().dialect.name != "sqlite":
        session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _PG_ADMISSION_LOCK_KEY})
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
