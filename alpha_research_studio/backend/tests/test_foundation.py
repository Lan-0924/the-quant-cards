"""Phase 1: health, proxy key, identity tokens, accounts, trusted client IP, limits."""

from __future__ import annotations

import time

import pytest
from sqlalchemy import select

from tests.conftest import API_KEY, headers, make_identity


def test_health_needs_no_auth_and_leaks_nothing(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["database"] is True
    assert set(body) == {"status", "database", "version"}


@pytest.mark.parametrize("key", [None, "", "wrong-key"])
def test_api_requires_proxy_key(client, key):
    r = client.get("/api/v1/auth/me", headers=headers(make_identity(), key=key))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_api_key"


def test_sync_creates_account_on_first_sign_in_then_updates(client):
    first = client.post("/api/v1/auth/sync", headers=headers(make_identity()))
    assert first.status_code == 200, first.text
    assert first.json()["created"] is True
    user = first.json()["user"]
    assert user["email"] == "alice@example.com" and user["provider"] == "google"

    again = client.post(
        "/api/v1/auth/sync", headers=headers(make_identity(email="Alice@Example.com", name="Alice B"))
    )
    assert again.status_code == 200
    assert again.json()["created"] is False
    assert again.json()["user"]["id"] == user["id"]
    assert again.json()["user"]["name"] == "Alice B"
    assert again.json()["user"]["email"] == "alice@example.com"  # normalised

    from studio.db import User, new_session

    with new_session() as s:
        assert len(s.scalars(select(User)).all()) == 1


def test_sync_without_identity_is_rejected(client):
    r = client.post("/api/v1/auth/sync", headers=headers())
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "sign_in_required"


@pytest.mark.parametrize(
    "token_kwargs, code",
    [
        ({"lifetime": -100, "iat": int(time.time()) - 200}, "identity_expired"),
        ({"secret": "another-secret-0123456789abcdef0123456789"}, "identity_invalid"),
        ({"audience": "someone-else"}, "identity_invalid"),
        ({"issuer": "evil"}, "identity_invalid"),
        ({"lifetime": 3600}, "identity_invalid"),  # longer than allowed max age
        ({"email": "not-an-email"}, "identity_invalid"),
        ({"sub": ""}, "identity_invalid"),
    ],
)
def test_invalid_identity_tokens(client, token_kwargs, code):
    r = client.get("/api/v1/auth/me", headers=headers(make_identity(**token_kwargs)))
    assert r.status_code == 401, r.text
    assert r.json()["error"]["code"] == code


def test_dev_identity_provider_rejected_in_production(monkeypatch, studio_env):
    from studio.config import Settings
    from studio.errors import Unauthorized
    from studio.security import decode_identity

    token = make_identity(provider="dev")
    monkeypatch.setenv("STUDIO_ENV", "production")
    prod = Settings(_env_file=None)  # type: ignore[call-arg]
    with pytest.raises(Unauthorized):
        decode_identity(token, prod)
    monkeypatch.setenv("STUDIO_ENV", "test")
    assert decode_identity(token, Settings(_env_file=None)).provider == "dev"  # type: ignore[call-arg]


def test_garbage_identity_token(client):
    r = client.get("/api/v1/auth/me", headers=headers("not.a.jwt"))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "identity_invalid"


def test_me_returns_profile_and_quota(client, alice):
    r = client.get("/api/v1/auth/me", headers=alice)
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["email"] == "alice@example.com"
    assert body["quota"] == {
        "running": 0, "queued": 0, "today": 0, "max_running": 1, "max_queued": 3, "daily_limit": 50,
    }


def test_me_requires_sign_in(client):
    r = client.get("/api/v1/auth/me", headers=headers())
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "sign_in_required"


def test_disabled_account_is_forbidden(client, alice):
    assert client.post("/api/v1/auth/sync", headers=alice).status_code == 200
    from studio.db import User, new_session

    with new_session() as s:
        u = s.scalars(select(User)).one()
        u.disabled = True
        s.commit()
    r = client.get("/api/v1/auth/me", headers=alice)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "account_disabled"


def test_delete_account_requires_confirmation_and_removes_user(client, alice):
    client.post("/api/v1/auth/sync", headers=alice)
    bad = client.request("DELETE", "/api/v1/auth/account", headers=alice, json={"confirm": "yes"})
    assert bad.status_code == 400
    ok = client.request("DELETE", "/api/v1/auth/account", headers=alice, json={"confirm": "DELETE"})
    assert ok.status_code == 204
    from studio.db import User, new_session

    with new_session() as s:
        assert s.scalars(select(User)).all() == []


def test_body_size_limit(client, alice):
    r = client.request(
        "DELETE", "/api/v1/auth/account", headers=alice, content=b'{"confirm":"' + b"x" * 70_000 + b'"}'
    )
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "payload_too_large"


def test_validation_errors_are_structured(client, alice):
    r = client.request("DELETE", "/api/v1/auth/account", headers=alice, json={})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


# --- trusted client IP and rate limiting -------------------------------------------------


def test_client_ip_header_trusted_only_with_proxy_key(studio_env):
    from starlette.requests import Request

    from studio.config import get_settings
    from studio.security import client_ip, verify_proxy_key

    def make(headers_: dict[str, str]) -> Request:
        scope = {
            "type": "http",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers_.items()],
            "client": ("10.0.0.9", 1234),
            "state": {},
        }
        return Request(scope)

    spoofed = make({"X-Studio-Client-IP": "1.2.3.4", "X-Forwarded-For": "5.6.7.8"})
    assert client_ip(spoofed) == "10.0.0.9"  # no key verified -> header ignored

    trusted = make({"X-API-Key": API_KEY, "X-Studio-Client-IP": "1.2.3.4", "X-Forwarded-For": "5.6.7.8"})
    verify_proxy_key(trusted, get_settings())
    assert client_ip(trusted) == "1.2.3.4"  # X-Forwarded-For never used

    malformed = make({"X-API-Key": API_KEY, "X-Studio-Client-IP": "not-an-ip"})
    verify_proxy_key(malformed, get_settings())
    assert client_ip(malformed) == "10.0.0.9"


def test_token_bucket_refills():
    from studio.ratelimit import TokenBucketLimiter

    now = [0.0]
    lim = TokenBucketLimiter(clock=lambda: now[0])
    assert all(lim.hit("s", "k", per_minute=3) == 0 for _ in range(3))
    wait = lim.hit("s", "k", per_minute=3)
    assert wait >= 1
    assert lim.hit("s", "other", per_minute=3) == 0  # keys are independent
    now[0] += 20.0  # 3/min -> one token per 20 s
    assert lim.hit("s", "k", per_minute=3) == 0


def test_sync_rate_limited_per_client_ip(monkeypatch, studio_env):
    monkeypatch.setenv("STUDIO_RATE_SYNC_PER_MIN", "2")
    from fastapi.testclient import TestClient

    from studio.config import reset_settings_cache
    from studio.main import create_app

    reset_settings_cache()
    with TestClient(create_app()) as c:
        tok = make_identity()
        for _ in range(2):
            assert c.post("/api/v1/auth/sync", headers=headers(tok, ip="203.0.113.5")).status_code == 200
        limited = c.post("/api/v1/auth/sync", headers=headers(tok, ip="203.0.113.5"))
        assert limited.status_code == 429
        assert int(limited.headers["Retry-After"]) >= 1
        # A different (trusted) client IP has its own bucket.
        assert c.post("/api/v1/auth/sync", headers=headers(tok, ip="203.0.113.6")).status_code == 200


def test_production_settings_require_strong_secrets(monkeypatch):
    from pydantic import ValidationError

    from studio.config import Settings

    monkeypatch.setenv("STUDIO_ENV", "production")
    monkeypatch.setenv("STUDIO_API_KEY", "short")
    monkeypatch.delenv("STUDIO_IDENTITY_JWT_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]
