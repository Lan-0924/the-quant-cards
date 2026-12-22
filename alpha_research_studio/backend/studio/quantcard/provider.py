"""Read-only QuantCard data provider for simulations.

Loading reproduces ``MatrixStore.load_universe_matrix`` exactly (the method is inherited
unchanged); only the two places where ``MatrixStore`` could *create* cache files are
overridden so that they raise instead:

* ``_build_matrix`` (called by ``load_matrix`` when a matrix file is missing), and
* ``monthly_membership`` when the membership file is missing.

``load_matrix`` is overridden only to read the full matrix through a byte-bounded,
process-local LRU (so a worker serves many jobs without re-reading 200 MB files); its
symbol/date slicing is the same code as ``MatrixStore.load_matrix``. Equality with the
original store is asserted by the data-dependent parity tests.
"""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ..config import get_settings
from ..errors import DataUnavailable
from .bootstrap import ensure_repo_importable, repo_commit

#: Studio universe id -> QuantCard universe file stem.
UNIVERSES: dict[str, str] = {
    "U20": "Universe20_2021-2026",
    "U50": "Universe50_2021-2026",
    "U80": "Universe80_2021-2026",
    "U100": "Universe100_2021-2026",
}
FREQ = "1h"


class MatrixCache:
    """Thread-safe LRU of full (unsliced) wide matrices, bounded by total bytes."""

    def __init__(self, max_bytes: int):
        self.max_bytes = max(0, int(max_bytes))
        self._items: OrderedDict[str, tuple[pd.DataFrame, int]] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    @property
    def size_bytes(self) -> int:
        return sum(size for _, size in self._items.values())

    def get(self, path: Path) -> pd.DataFrame:
        key = str(path)
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                self.hits += 1
                return self._items[key][0]
        frame = pd.read_parquet(path, engine="pyarrow")
        size = int(frame.memory_usage(index=True, deep=False).sum())
        with self._lock:
            self.misses += 1
            if size <= self.max_bytes:
                self._items[key] = (frame, size)
                self._items.move_to_end(key)
                while self.size_bytes > self.max_bytes and len(self._items) > 1:
                    self._items.popitem(last=False)
        return frame

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


def _make_store_class():
    ensure_repo_importable()
    from shared.data.matrix import MatrixStore, MatrixStoreConfig  # noqa: PLC0415
    from shared.data.validation import validate_matrix  # noqa: PLC0415

    class ReadOnlyMatrixStore(MatrixStore):
        """``MatrixStore`` that can only read existing cache files."""

        def __init__(self, config: MatrixStoreConfig, cache: MatrixCache):
            super().__init__(config)
            self._cache = cache

        def _build_matrix(self, feature, *, freq, method):  # noqa: D401 - override
            raise DataUnavailable(
                f"datafield {feature}:{method} is not available on this server",
                code="data_unavailable",
            )

        def monthly_membership(self, universe: str) -> pd.DataFrame:
            path = self.config.cache_dir / f"membership__{universe}.parquet"
            if not path.is_file():
                raise DataUnavailable("universe membership is not available on this server", code="data_unavailable")
            return self._cache.get(path).astype(bool)

        def load_matrix(self, feature, *, symbols=None, freq="1h", method="last", start=None, end=None, use_cache=True):
            path = self.config.cache_dir / f"{feature}__{freq or '5min'}__{method}.parquet"
            if not path.is_file():
                self._build_matrix(feature, freq=freq, method=method)  # raises
            wide = self._cache.get(path)
            # --- identical to MatrixStore.load_matrix after the cache read ---------------
            if symbols is not None:
                keep = [s for s in symbols if s in wide.columns]
                wide = wide.loc[:, keep]
            tz = getattr(wide.index, "tz", None)

            def bound(value):
                stamp = pd.Timestamp(value)
                if tz is None:
                    return stamp.tz_localize(None) if stamp.tz is not None else stamp
                return stamp.tz_localize(tz) if stamp.tz is None else stamp.tz_convert(tz)

            if start is not None:
                wide = wide.loc[wide.index >= bound(start)]
            if end is not None:
                wide = wide.loc[wide.index <= bound(end)]
            return validate_matrix(wide.astype("float64"), name=f"matrix[{feature}]")

    return ReadOnlyMatrixStore, MatrixStoreConfig


@dataclass(slots=True)
class LoadedData:
    features: dict[str, pd.DataFrame]
    bar_returns: pd.DataFrame
    files: list[Path] = field(default_factory=list)


class QuantCardProvider:
    """Loads feature panels and market returns exactly like QuantCard's pool evaluator."""

    name = "quantcard"

    def __init__(self, cache_bytes: int | None = None):
        settings = get_settings()
        store_cls, config_cls = _make_store_class()
        # Same layout QuantCard uses, rooted at the configured data directory.
        config = config_cls.default(settings.resolved_data_dir)
        self.cache_dir = config.cache_dir
        self.cache = MatrixCache(settings.matrix_cache_bytes if cache_bytes is None else cache_bytes)
        self.store = store_cls(config, self.cache)

    def _matrix_path(self, feature: str, agg: str) -> Path:
        return self.cache_dir / f"{feature}__{FREQ}__{agg}.parquet"

    def load(self, leaves: set[tuple[str, str]], universe: str, start, end) -> LoadedData:
        """Recipe of ``scripts/quantcards/pool_aggregate.py::UniverseEvaluator.load_features``."""
        ensure_repo_importable()
        from shared.data.returns import bar_returns_from_close  # noqa: PLC0415

        stem = UNIVERSES[universe]
        leaves = set(leaves) | {("close", "last")}
        matrices: dict[str, pd.DataFrame] = {}
        for feat, agg in sorted(leaves):
            matrices[f"{feat}:{agg}"] = self.store.load_universe_matrix(
                feat, stem, freq=FREQ, method=agg, start=start, end=end
            )
        cols = matrices["close:last"].columns
        matrices = {k: v.reindex(columns=cols) for k, v in matrices.items()}
        raw_close = self.store.load_matrix("close", freq=FREQ, method="last", start=start, end=end).reindex(columns=cols)
        files = [self._matrix_path(f, a) for f, a in sorted(leaves)]
        files.append(self.cache_dir / f"membership__{stem}.parquet")
        return LoadedData(features=matrices, bar_returns=bar_returns_from_close(raw_close), files=files)

    def fingerprint(self, files: list[Path]) -> str:
        return data_fingerprint(files)


def data_fingerprint(files: list[Path]) -> str:
    """sha256 over (file name, size, mtime) of the data files used plus the repo commit."""
    h = hashlib.sha256()
    for path in sorted(set(files), key=lambda p: p.name):
        st = path.stat()
        h.update(f"{path.name}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    h.update(f"commit|{repo_commit() or 'unknown'}".encode())
    return h.hexdigest()[:24]
