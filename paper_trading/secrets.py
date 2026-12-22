"""Credential loading. Values are never logged or included in error messages."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ApiCredentials:
    key: str
    secret: str

    def __repr__(self) -> str:  # keep secrets out of logs and tracebacks
        return "ApiCredentials(key=<hidden>, secret=<hidden>)"


def load_credentials(path: Path) -> ApiCredentials:
    """Read ``{"key": ..., "secret": ...}`` from ``path``."""
    if not path.exists():
        raise FileNotFoundError(f"credential file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise ValueError(f"{path} is not valid JSON") from None
    key, secret = data.get("key"), data.get("secret")
    if not isinstance(key, str) or not isinstance(secret, str) or not key or not secret:
        raise ValueError(f"{path} must contain non-empty string fields 'key' and 'secret'")
    return ApiCredentials(key=key.strip(), secret=secret.strip())
