"""Request authentication: the proxy secret, the user identity token and the client IP.

Trust model (see docs/operations/RATE_LIMITING.md and docs/architecture/ARCHITECTURE.md):

* Only the Next.js server-side proxy talks to this API. It proves itself with the shared
  secret ``X-API-Key``. Requests without a valid key are rejected before anything else.
* A signed-in user is identified by ``X-Studio-Identity``: a short-lived HS256 JWT minted by
  the proxy from the Auth.js (Google) session. The backend never sees Google tokens.
* The client IP used for rate limiting is read **only** from ``X-Studio-Client-IP`` on a
  request that carried a valid proxy key. ``X-Forwarded-For`` / ``Forwarded`` are ignored.
"""

from __future__ import annotations

import hmac
import ipaddress
from dataclasses import dataclass

import jwt
from fastapi import Request

from .config import Settings
from .errors import Unauthorized

PROXY_KEY_HEADER = "x-api-key"
IDENTITY_HEADER = "x-studio-identity"
CLIENT_IP_HEADER = "x-studio-client-ip"


@dataclass(frozen=True, slots=True)
class Identity:
    provider: str
    sub: str
    email: str
    name: str | None


def verify_proxy_key(request: Request, settings: Settings) -> None:
    expected = settings.api_key.get_secret_value() if settings.api_key else ""
    if not expected:
        if settings.env == "production":  # pragma: no cover - guarded by Settings validator
            raise Unauthorized("proxy key not configured")
        # Development without a key: allowed so the API can be explored locally.
        request.state.proxy_verified = settings.env != "production"
        return
    supplied = request.headers.get(PROXY_KEY_HEADER, "")
    if not supplied or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise Unauthorized("missing or invalid API key", code="invalid_api_key")
    request.state.proxy_verified = True


def client_ip(request: Request) -> str:
    """Client IP for rate limiting. Trusts the proxy header only after key verification."""
    if getattr(request.state, "proxy_verified", False):
        raw = request.headers.get(CLIENT_IP_HEADER, "").strip()
        if raw:
            try:
                return str(ipaddress.ip_address(raw))
            except ValueError:
                pass
    return request.client.host if request.client else "unknown"


def decode_identity(token: str, settings: Settings) -> Identity:
    secret = settings.identity_jwt_secret.get_secret_value() if settings.identity_jwt_secret else ""
    if not secret:
        raise Unauthorized("identity verification is not configured", code="identity_unconfigured")
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            audience=settings.identity_jwt_audience,
            issuer=settings.identity_jwt_issuer,
            leeway=settings.identity_jwt_leeway_s,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("session token expired", code="identity_expired") from exc
    except jwt.PyJWTError as exc:
        raise Unauthorized("invalid session token", code="identity_invalid") from exc

    lifetime = int(claims["exp"]) - int(claims["iat"])
    if lifetime > settings.identity_jwt_max_age_s:
        raise Unauthorized("session token lifetime too long", code="identity_invalid")

    sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    provider = str(claims.get("provider") or "google").strip()
    if not sub or not email or "@" not in email or len(sub) > 255 or len(email) > 320:
        raise Unauthorized("session token is missing required claims", code="identity_invalid")
    # "dev" is the local test identity (frontend STUDIO_DEV_LOGIN); never valid in production.
    allowed = {"google"} if settings.env == "production" else {"google", "dev"}
    if provider not in allowed:
        raise Unauthorized("unsupported identity provider", code="identity_invalid")
    name = claims.get("name")
    name = str(name).strip()[:200] if name else None
    return Identity(provider=provider, sub=sub, email=email, name=name)


def identity_from_request(request: Request, settings: Settings) -> Identity | None:
    token = request.headers.get(IDENTITY_HEADER)
    if not token:
        return None
    return decode_identity(token, settings)
