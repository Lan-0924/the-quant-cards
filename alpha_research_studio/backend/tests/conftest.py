"""Shared fixtures: an isolated settings/DB per test, a test client and identity tokens."""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from pathlib import Path

import jwt
import pytest

API_KEY = "test-proxy-key-0123456789abcdef0123456789"
JWT_SECRET = "test-identity-secret-0123456789abcdef012345"


def _apply_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, **extra: str) -> None:
    monkeypatch.setenv("STUDIO_ENV", "test")
    monkeypatch.setenv("STUDIO_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("STUDIO_API_KEY", API_KEY)
    monkeypatch.setenv("STUDIO_IDENTITY_JWT_SECRET", JWT_SECRET)
    monkeypatch.setenv("STUDIO_LOG_LEVEL", "WARNING")
    for key, value in extra.items():
        monkeypatch.setenv(key, value)


def migrate_to_head() -> None:
    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "migrations"))
    command.upgrade(cfg, "head")


@pytest.fixture()
def studio_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    """Fresh settings + migrated SQLite database for one test."""
    from studio.config import reset_settings_cache
    from studio.db.session import reset_engines
    from studio.ratelimit import limiter

    _apply_env(monkeypatch, tmp_path)
    reset_settings_cache()
    reset_engines()
    limiter.reset()
    migrate_to_head()
    yield tmp_path
    reset_engines()
    reset_settings_cache()
    limiter.reset()


@pytest.fixture()
def client(studio_env: Path):
    from fastapi.testclient import TestClient

    from studio.main import create_app

    with TestClient(create_app()) as c:
        yield c


def make_identity(
    sub: str = "google-sub-alice",
    email: str = "alice@example.com",
    name: str | None = "Alice",
    *,
    secret: str = JWT_SECRET,
    lifetime: int = 60,
    iat: int | None = None,
    audience: str = "studio-backend",
    issuer: str = "studio-proxy",
    **extra: object,
) -> str:
    now = int(time.time()) if iat is None else iat
    claims = {
        "iss": issuer,
        "aud": audience,
        "sub": sub,
        "email": email,
        "iat": now,
        "exp": now + lifetime,
        "provider": "google",
        **extra,
    }
    if name is not None:
        claims["name"] = name
    return jwt.encode(claims, secret, algorithm="HS256")


def headers(identity: str | None = None, *, key: str | None = API_KEY, ip: str | None = None) -> dict[str, str]:
    h: dict[str, str] = {}
    if key is not None:
        h["X-API-Key"] = key
    if identity is not None:
        h["X-Studio-Identity"] = identity
    if ip is not None:
        h["X-Studio-Client-IP"] = ip
    return h


@pytest.fixture()
def alice() -> dict[str, str]:
    return headers(make_identity())


@pytest.fixture()
def bob() -> dict[str, str]:
    return headers(make_identity(sub="google-sub-bob", email="bob@example.com", name="Bob"))


def data_available() -> bool:
    """True when the QuantCard matrix cache is reachable (data-dependent tests)."""
    from studio.config import DEFAULT_REPO_ROOT

    root = Path(os.environ.get("QUANT_DATA_DIR") or (DEFAULT_REPO_ROOT / "research_data"))
    return (root / "cache" / "matrix" / "close__1h__last.parquet").is_file()
