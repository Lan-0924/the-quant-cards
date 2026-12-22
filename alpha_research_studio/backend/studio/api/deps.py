"""FastAPI dependencies shared by the routers."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import User, get_db
from ..errors import TooManyRequests, Unauthorized
from ..ratelimit import limiter
from ..security import client_ip, identity_from_request, verify_proxy_key
from ..services.users import ensure_active, upsert_user


def settings_dep() -> Settings:
    return get_settings()


def require_proxy(request: Request, settings: Settings = Depends(settings_dep)) -> None:
    """Applied to every /api/v1 route: only the trusted proxy may call the API."""
    verify_proxy_key(request, settings)


def optional_user(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(settings_dep),
) -> User | None:
    identity = identity_from_request(request, settings)
    if identity is None:
        return None
    user, _ = upsert_user(session, identity)
    return ensure_active(user)


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise Unauthorized("sign in to use this feature", code="sign_in_required")
    return user


def rate_limited(scope: str, setting_name: str, cost: float = 1.0) -> Callable[..., None]:
    """Dependency factory for public endpoints: token bucket keyed by the trusted client IP."""

    def _dep(
        request: Request,
        settings: Settings = Depends(settings_dep),
    ) -> None:
        per_minute = int(getattr(settings, setting_name))
        wait = limiter.hit(scope, f"ip:{client_ip(request)}", per_minute, cost)
        if wait:
            raise TooManyRequests(
                "too many requests, please slow down",
                headers={"Retry-After": str(int(wait))},
                details={"scope": scope, "retry_after_s": int(wait)},
            )

    return _dep


def user_rate_limited(scope: str, setting_name: str, cost: float = 1.0) -> Callable[..., User]:
    """Rate limit keyed by the authenticated user (for signed-in endpoints)."""

    def _dep(
        user: User = Depends(current_user),
        settings: Settings = Depends(settings_dep),
    ) -> User:
        per_minute = int(getattr(settings, setting_name))
        wait = limiter.hit(scope, f"user:{user.id}", per_minute, cost)
        if wait:
            raise TooManyRequests(
                "too many requests, please slow down",
                headers={"Retry-After": str(int(wait))},
                details={"scope": scope, "retry_after_s": int(wait)},
            )
        return user

    return _dep
