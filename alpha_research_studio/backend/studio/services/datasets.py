"""Dataset catalogue: coverage and universe statistics derived from the QuantCard cache.

Only metadata is exposed (dates, counts, field names). No filesystem paths, no prices.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..config import get_settings
from ..quantcard.provider import UNIVERSES
from ..registry.service import datafield_docs, declared_aggregations
from ..simulation.settings import COVERAGE_END, COVERAGE_START, DATASET_ID, FIXED, PRESETS

_REGISTRY = Path(__file__).resolve().parents[1] / "registry"


@lru_cache(maxsize=1)
def universe_docs() -> dict:
    return json.loads((_REGISTRY / "universe_docs.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _universe_stats() -> dict[str, dict]:
    """Monthly membership sizes per universe, read from the existing membership files."""
    import pandas as pd

    cache_dir = get_settings().matrix_cache_dir
    out: dict[str, dict] = {}
    for uid, stem in UNIVERSES.items():
        path = cache_dir / f"membership__{stem}.parquet"
        if not path.is_file():
            continue
        m = pd.read_parquet(path).astype(bool)
        sizes = m.sum(axis=1)
        out[uid] = {
            "symbols_ever": int(m.any(axis=0).sum()),
            "min_members": int(sizes.min()),
            "max_members": int(sizes.max()),
            "first_month": m.index[0].strftime("%Y-%m"),
            "last_month": m.index[-1].strftime("%Y-%m"),
            "monthly": [{"month": ts.strftime("%Y-%m"), "members": int(n)} for ts, n in sizes.items()],
        }
    return out


def clear_dataset_cache() -> None:
    _universe_stats.cache_clear()


def dataset_summary() -> dict:
    settings = get_settings()
    synthetic = settings.data_provider == "synthetic"
    stats = {} if synthetic else _universe_stats()
    docs = universe_docs()
    fields = datafield_docs()["fields"]
    declared = declared_aggregations()
    return {
        "id": DATASET_ID,
        "name": "QuantCard Binance USDT-M price/volume, hourly",
        "market": docs["market"],
        "frequency": "1h",
        "timezone": "UTC",
        "bar_convention": "A bar stamped t aggregates the 5-minute klines in [t, t+1h) (left-closed, left-labelled).",
        "coverage_start": COVERAGE_START.isoformat(),
        "coverage_end": COVERAGE_END.isoformat(),
        "presets": {k: {"start": a.isoformat(), "end": b.isoformat()} for k, (a, b) in PRESETS.items()},
        "available": synthetic or bool(stats),
        "synthetic": synthetic,
        "n_datafields": len(fields),
        "n_field_aggregations": sum(len(v) for v in declared.values()),
        "methodology": FIXED,
        "universe_method": {k: v for k, v in docs.items() if k not in ("universes", "source")},
        "universes": [
            {
                "id": uid,
                "entry_rank": spec["entry_rank"],
                "exit_rank": spec["exit_rank"],
                **({k: v for k, v in stats[uid].items()} if uid in stats else {}),
            }
            for uid, spec in docs["universes"].items()
        ],
    }
