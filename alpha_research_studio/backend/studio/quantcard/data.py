"""Read-only view of the QuantCard matrix cache.

The studio never builds or writes cache files. Availability is decided purely from the
files already present in ``<QUANT_DATA_DIR>/cache/matrix`` (the wide
``<feature>__<freq>__<agg>.parquet`` matrices produced by QuantCard's ``MatrixStore``).
Loading for simulations is added in :mod:`studio.quantcard.provider`.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from ..config import get_settings

RESEARCH_FREQ = "1h"
_MATRIX_RE = re.compile(r"^(?P<feature>[a-z0-9_]+)__(?P<freq>[0-9a-z]+)__(?P<agg>[a-z]+)\.parquet$")


def matrix_cache_dir() -> Path:
    return get_settings().matrix_cache_dir


@lru_cache(maxsize=4)
def _scan(directory: str) -> dict[str, tuple[str, ...]]:
    path = Path(directory)
    found: dict[str, set[str]] = {}
    if path.is_dir():
        for entry in path.iterdir():
            m = _MATRIX_RE.match(entry.name)
            if m and m.group("freq") == RESEARCH_FREQ and entry.is_file():
                found.setdefault(m.group("feature"), set()).add(m.group("agg"))
    return {k: tuple(sorted(v)) for k, v in sorted(found.items())}


def available_aggregations() -> dict[str, tuple[str, ...]]:
    """``{feature: (agg, ...)}`` for every 1h matrix present in the cache."""
    return _scan(str(matrix_cache_dir()))


def clear_availability_cache() -> None:
    _scan.cache_clear()
