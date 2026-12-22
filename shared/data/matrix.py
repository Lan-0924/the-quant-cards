"""Feature-matrix loading, resampling and universe masking.

The feature store holds one long-format parquet per symbol
(``timestamp, symbol, <features...>`` at 5m). The operator library and the
expression engine need the canonical **wide** form::

    index   = timestamp (unique, monotonically increasing)
    columns = symbol
    values  = float64

This module is the bridge. It is also the single place where the canonical data
contract is asserted (spec addendum A7), so operators can assume a sorted,
unique index and skip per-call checks in the AutoAlpha inner loop.

Pivoting hundreds of small parquet files on every research iteration would
dominate all operator cost combined, so wide matrices are cached to a single
parquet per ``(feature, freq)``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from shared.paths import DATA_DIR

from .validation import validate_matrix

logger = logging.getLogger(__name__)

#: Aggregation methods allowed when resampling 5m bars to a research timeframe.
#: These are exactly the methods the AutoAlpha search space may sample over
#: (SAD section 4.5).
AGG_METHODS: tuple[str, ...] = ("last", "mean", "sum", "max", "min", "std", "first")

#: Column names that identify a row rather than carry feature data.
ID_COLUMNS: tuple[str, ...] = ("timestamp", "symbol")


@dataclass(frozen=True, slots=True)
class MatrixStoreConfig:
    """Locations used by :class:`MatrixStore`.

    Attributes:
        feature_dir: Directory of long-format per-symbol feature parquets.
        cache_dir: Directory for cached wide matrices.
        universe_dir: Directory holding universe membership parquets.
    """

    feature_dir: Path
    cache_dir: Path
    universe_dir: Path

    @classmethod
    def default(cls, root: Path | str | None = None) -> "MatrixStoreConfig":
        """Config rooted at the research dataset (``shared.paths.DATA_DIR`` by default).

        ``DATA_DIR`` is ``<project>/research_data`` unless ``QUANT_DATA_DIR`` is set.
        """
        root = Path(root) if root is not None else DATA_DIR
        raw_dir = root / "raw"
        universe_dir = raw_dir if raw_dir.exists() and any(raw_dir.glob("*.parquet")) else root / "universe"
        return cls(
            feature_dir=root / "feature_store" / "price_volume",
            cache_dir=root / "cache" / "matrix",
            universe_dir=universe_dir,
        )


def _month_start(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Floor a DatetimeIndex to the first instant of its month, keeping tz.

    Avoids ``to_period()``, which drops timezone information (and warns).
    """
    normalized = index.normalize()
    return normalized - pd.to_timedelta(normalized.day - 1, unit="D")


def _resample_wide(wide: pd.DataFrame, freq: str, method: str) -> pd.DataFrame:
    """Resample a wide matrix to ``freq`` with ``method``.

    Uses ``closed="left", label="left"`` so a bar is stamped with its **open**
    time and aggregates only bars that fall inside it. No future bar can leak
    into a completed bar, which is what makes the aggregation look-ahead free
    (SAD section 4.5).
    """
    if method not in AGG_METHODS:
        raise ValueError(f"method must be one of {AGG_METHODS}, got {method!r}")
    resampler = wide.resample(freq, closed="left", label="left")
    aggregated = getattr(resampler, method)()
    # An empty target bar yields NaN for `last`/`mean` but 0.0 for `sum`; make
    # the "no data" case consistently NaN so downstream NaN policy holds.
    if method == "sum":
        counts = wide.notna().resample(freq, closed="left", label="left").sum()
        aggregated = aggregated.where(counts > 0)
    return aggregated


class MatrixStore:
    """Loads wide feature matrices from the long-format feature store."""

    def __init__(self, config: MatrixStoreConfig | None = None) -> None:
        self.config = config or MatrixStoreConfig.default()

    # -- discovery ------------------------------------------------------

    def available_symbols(self) -> list[str]:
        """Symbols with a feature file, sorted."""
        directory = self.config.feature_dir
        if not directory.exists():
            raise FileNotFoundError(f"feature directory not found: {directory}")
        return sorted(p.stem for p in directory.glob("*.parquet"))

    def available_features(self) -> list[str]:
        """Feature column names, read from the first available file."""
        symbols = self.available_symbols()
        if not symbols:
            raise FileNotFoundError(f"no parquet files in {self.config.feature_dir}")
        path = self.config.feature_dir / f"{symbols[0]}.parquet"
        columns = pd.read_parquet(path, engine="pyarrow").columns
        return [c for c in columns if c not in ID_COLUMNS]

    # -- loading --------------------------------------------------------

    def load_matrix(
        self,
        feature: str,
        *,
        symbols: list[str] | None = None,
        freq: str | None = "1h",
        method: str = "last",
        start: str | pd.Timestamp | None = None,
        end: str | pd.Timestamp | None = None,
        use_cache: bool = True,
    ) -> pd.DataFrame:
        """Load one feature as a wide ``timestamp x symbol`` matrix.

        Args:
            feature: Feature column name, e.g. ``"close"`` or ``"order_imbalance"``.
            symbols: Restrict to these symbols; ``None`` loads all available.
            freq: Target research frequency (pandas offset alias). ``None`` keeps
                the native 5m resolution.
            method: Aggregation used when resampling, one of :data:`AGG_METHODS`.
            start: Optional inclusive lower time bound.
            end: Optional inclusive upper time bound.
            use_cache: Read/write the wide-matrix parquet cache.

        Returns:
            Validated wide DataFrame, float64, index sorted and unique.

        Raises:
            FileNotFoundError: If the feature directory is missing.
            KeyError: If ``feature`` is not present in the source files.
        """
        cache_path = (
            self.config.cache_dir / f"{feature}__{freq or '5min'}__{method}.parquet"
        )
        wide: pd.DataFrame | None = None

        if use_cache and cache_path.exists():
            wide = pd.read_parquet(cache_path, engine="pyarrow")
            logger.debug("matrix cache hit: %s", cache_path.name)
        else:
            wide = self._build_matrix(feature, freq=freq, method=method)
            if use_cache:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                wide.to_parquet(cache_path, engine="pyarrow", compression="zstd")
                logger.info("cached wide matrix -> %s", cache_path)

        if symbols is not None:
            missing = [s for s in symbols if s not in wide.columns]
            if missing:
                logger.warning("symbols absent from feature store: %s", missing[:5])
            keep = [s for s in symbols if s in wide.columns]
            wide = wide.loc[:, keep]

        tz = getattr(wide.index, "tz", None)

        def bound(value: str | pd.Timestamp) -> pd.Timestamp:
            """Coerce a user bound to the matrix index's tz-awareness."""
            stamp = pd.Timestamp(value)
            if tz is None:
                return stamp.tz_localize(None) if stamp.tz is not None else stamp
            return stamp.tz_localize(tz) if stamp.tz is None else stamp.tz_convert(tz)

        if start is not None:
            wide = wide.loc[wide.index >= bound(start)]
        if end is not None:
            wide = wide.loc[wide.index <= bound(end)]

        return validate_matrix(wide.astype("float64"), name=f"matrix[{feature}]")

    def _build_matrix(
        self, feature: str, *, freq: str | None, method: str
    ) -> pd.DataFrame:
        """Read every per-symbol file and pivot to wide form."""
        symbols = self.available_symbols()
        if not symbols:
            raise FileNotFoundError(f"no parquet files in {self.config.feature_dir}")

        series: dict[str, pd.Series] = {}
        for symbol in symbols:
            path = self.config.feature_dir / f"{symbol}.parquet"
            try:
                frame = pd.read_parquet(
                    path, columns=["timestamp", feature], engine="pyarrow"
                )
            except (ValueError, KeyError):
                # Column genuinely missing from this file.
                continue
            if frame.empty:
                continue
            column = (
                frame.set_index("timestamp")[feature]
                .astype("float64")
                .sort_index()
            )
            # Duplicate timestamps would break the canonical contract; keep last.
            column = column[~column.index.duplicated(keep="last")]
            series[symbol] = column

        if not series:
            raise KeyError(
                f"feature {feature!r} not found in any file under "
                f"{self.config.feature_dir}"
            )

        wide = pd.DataFrame(series).sort_index()
        wide.index.name = "timestamp"

        if freq is not None:
            wide = _resample_wide(wide, freq, method)

        return wide.astype("float64")

    # -- universe -------------------------------------------------------

    def monthly_membership(self, universe: str) -> pd.DataFrame:
        """Monthly membership table for ``universe`` (cached).

        The universe files store the *bars* that belong to the universe (roughly
        10M rows), so membership is recovered as "this symbol has at least one
        row in this month". Scanning that file costs ~60s, so the compact
        ``month x symbol`` boolean table is cached to parquet.

        Args:
            universe: Universe file stem, e.g. ``"TOP20_2021_2025"``.

        Returns:
            Boolean DataFrame indexed by month start (timestamp), symbols as
            columns.

        Raises:
            FileNotFoundError: If the universe parquet does not exist.
        """
        cache_path = self.config.cache_dir / f"membership__{universe}.parquet"
        if cache_path.exists():
            return pd.read_parquet(cache_path, engine="pyarrow").astype(bool)

        path = self.config.universe_dir / f"{universe}.parquet"
        if not path.exists():
            alt_dirs = [
                self.config.universe_dir.parent / "raw",
                self.config.universe_dir.parent / "universe",
            ]
            for alt in alt_dirs:
                candidate = alt / f"{universe}.parquet"
                if candidate.exists():
                    path = candidate
                    break
            else:
                raise FileNotFoundError(f"universe file not found: {path}")

        members = pd.read_parquet(
            path, columns=["timestamp", "symbol"], engine="pyarrow"
        )
        stamps = pd.DatetimeIndex(members["timestamp"])
        if stamps.tz is None:
            stamps = stamps.tz_localize("UTC")
        else:
            stamps = stamps.tz_convert("UTC")

        pairs = pd.DataFrame(
            {
                # floor("D") then month start keeps everything tz-aware, avoiding
                # the PeriodArray "drops timezone information" warning.
                "month": _month_start(stamps),
                "symbol": members["symbol"].astype("string"),
            }
        ).drop_duplicates()

        monthly = pd.crosstab(pairs["month"], pairs["symbol"]).astype(bool)
        monthly.index = pd.DatetimeIndex(monthly.index, name="month")

        cache_path.parent.mkdir(parents=True, exist_ok=True)
        monthly.to_parquet(cache_path, engine="pyarrow", compression="zstd")
        logger.info("cached universe membership -> %s", cache_path)
        return monthly

    def load_universe_mask(
        self,
        universe: str,
        *,
        index: pd.DatetimeIndex,
        columns: pd.Index,
    ) -> pd.DataFrame:
        """Build a boolean membership mask aligned to ``index`` x ``columns``.

        Membership is monthly (the universe is rebalanced monthly), so the
        monthly table is broadcast onto the research grid by flooring each
        timestamp to its month.

        Args:
            universe: Universe file stem, e.g. ``"TOP20_2021_2025"``.
            index: Target timestamp index.
            columns: Target symbol columns.

        Returns:
            Boolean DataFrame, ``True`` where the symbol is an active member.
        """
        monthly = self.monthly_membership(universe)

        utc_index = (
            index.tz_convert("UTC")
            if index.tz is not None
            else index.tz_localize("UTC")
        )
        month_starts = _month_start(utc_index)

        monthly = monthly.reindex(columns=columns, fill_value=False)
        mask = monthly.reindex(index=month_starts, fill_value=False)
        mask.index = index
        return mask.fillna(False).astype(bool)

    def apply_universe_mask(
        self, matrix: pd.DataFrame, mask: pd.DataFrame
    ) -> pd.DataFrame:
        """Set out-of-universe cells to NaN.

        This is what makes the dynamic-universe NaN policy real: an asset outside
        the active universe is *missing*, so cross-sectional operators exclude it
        and time-series operators see a gap rather than stale data.

        Args:
            matrix: Wide feature matrix.
            mask: Boolean mask from :meth:`load_universe_mask`.

        Returns:
            New DataFrame with the same labels as ``matrix``.
        """
        aligned = mask.reindex(index=matrix.index, columns=matrix.columns)
        aligned = aligned.fillna(False).astype(bool)
        return matrix.where(aligned)

    def load_universe_matrix(
        self,
        feature: str,
        universe: str,
        *,
        freq: str = "1h",
        method: str = "last",
        start: str | pd.Timestamp | None = None,
        end: str | pd.Timestamp | None = None,
        use_cache: bool = True,
        drop_empty_columns: bool = True,
    ) -> pd.DataFrame:
        """Convenience: load a feature and mask it to a universe in one call.

        Note:
            This method is intended for feature matrices used in alpha expressions.
            Do NOT pass the universe-masked 'close' matrix from this method into
            bar_returns_from_close() for PnL evaluation. Market returns must be
            computed from raw continuous prices (load_matrix('close', ...) or
            load_bar_returns(...)) to avoid treating dynamic universe exits as
            missing prices or delistings.

        Args:
            feature: Feature column name.
            universe: Universe file stem.
            freq: Research frequency.
            method: Resampling aggregation.
            start: Optional inclusive lower time bound.
            end: Optional inclusive upper time bound.
            use_cache: Use the wide-matrix cache.
            drop_empty_columns: Drop symbols that are never universe members in
                the requested window, keeping matrices narrow.

        Returns:
            Wide, universe-masked, validated matrix.
        """
        matrix = self.load_matrix(
            feature,
            freq=freq,
            method=method,
            start=start,
            end=end,
            use_cache=use_cache,
        )
        mask = self.load_universe_mask(
            universe, index=matrix.index, columns=matrix.columns
        )
        masked = self.apply_universe_mask(matrix, mask)
        if drop_empty_columns:
            keep = masked.columns[masked.notna().any(axis=0)]
            masked = masked.loc[:, keep]
        return validate_matrix(masked, name=f"matrix[{feature}@{universe}]")

    def load_bar_returns(
        self,
        *,
        symbols: list[str] | None = None,
        freq: str = "1h",
        start: str | pd.Timestamp | None = None,
        end: str | pd.Timestamp | None = None,
        use_cache: bool = True,
    ) -> pd.DataFrame:
        """Load continuous market returns from raw close prices.

        Always computes returns from unmasked raw close prices, preserving
        genuine market price continuity across dynamic universe transitions.
        """
        from .returns import bar_returns_from_close

        raw_close = self.load_matrix(
            "close",
            symbols=symbols,
            freq=freq,
            method="last",
            start=start,
            end=end,
            use_cache=use_cache,
        )
        return bar_returns_from_close(raw_close)


def forward_returns(
    close: pd.DataFrame, horizon: int = 1
) -> pd.DataFrame:
    """Forward simple return over ``horizon`` bars, aligned to the signal bar.

    Formula::

        r[t] = close[t + horizon] / close[t] - 1

    The value at row ``t`` describes the future, so this matrix is **only** for
    evaluation (IC, PnL attribution) and must never be fed into an operator as a
    feature — that would be look-ahead by construction.

    Args:
        close: Wide close-price matrix.
        horizon: Number of bars held.

    Returns:
        DataFrame with the same labels; the final ``horizon`` rows are NaN.

    Raises:
        ValueError: If ``horizon`` is not positive.
    """
    if horizon <= 0:
        raise ValueError(f"horizon must be > 0, got {horizon}")
    future = close.shift(-horizon)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = future / close.where(close.abs() > 0) - 1.0
    return out.replace([np.inf, -np.inf], np.nan)
