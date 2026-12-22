"""Time-series operators.

Every operator acts independently per symbol (column) and obeys a hard
no-look-ahead rule: at timestamp ``t`` only ``t, t-1, t-2, ...`` may be read.
Rolling windows are ``[t - window + 1, t]`` — right-aligned, current bar
included, never centred.

The non-trivial operators are implemented as ``_*_kernel`` NumPy functions with
a thin pandas wrapper, so the expression engine can later call the kernels
directly on raw arrays (see spec addendum, "Implementation-structure decision").
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .registry import operator
from .utils import (
    EPSILON,
    Matrix,
    rolling_blocks,
    safe_div,
    sanitize_numeric,
    sliding_windows,
    to_float_array,
    validate_min_periods,
    validate_window,
    wrap_like,
)

__all__ = [
    "ts_mean",
    "ts_sum",
    "ts_std",
    "ts_var",
    "ts_min",
    "ts_max",
    "ts_median",
    "ts_rank",
    "ts_delta",
    "ts_return",
    "ts_log_return",
    "ts_zscore",
    "ts_argmax",
    "ts_argmin",
    "ts_decay_linear",
    "ts_backfill",
]


# ---------------------------------------------------------------------------
# Simple rolling aggregates (pandas rolling is already vectorised in C)
# ---------------------------------------------------------------------------

@operator(
    name="ts_mean",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Rolling mean.",
    param_names=("window", "min_periods"),
)
def ts_mean(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling mean over ``[t - window + 1, t]``.

    Axis:
        Time-series per symbol.

    Args:
        x: DataFrame indexed by timestamp with symbols as columns.
        window: Positive integer window length.
        min_periods: Minimum valid observations required; defaults to ``window``.

    Returns:
        DataFrame with the same labels.

    Raises:
        TypeError: If ``window`` is not an int.
        ValueError: If ``window <= 0`` or ``min_periods`` is out of range.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return sanitize_numeric(x.rolling(window, min_periods=min_periods).mean())


@operator(
    name="ts_sum",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Rolling sum.",
    param_names=("window", "min_periods"),
)
def ts_sum(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling sum over ``[t - window + 1, t]``.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return sanitize_numeric(x.rolling(window, min_periods=min_periods).sum())


@operator(
    name="ts_std",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="NOT_APPLICABLE",
    description="Rolling standard deviation (ddof=0).",
    param_names=("window", "min_periods"),
)
def ts_std(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling standard deviation with ``ddof=0``.

    ``ddof=0`` matches the cross-sectional :func:`~quantcards.operators.zscore`
    convention, so the two z-scores are directly comparable.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels. A constant window yields ``0.0``.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return sanitize_numeric(x.rolling(window, min_periods=min_periods).std(ddof=0))


@operator(
    name="ts_var",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="NOT_APPLICABLE",
    description="Rolling variance (ddof=0).",
    param_names=("window", "min_periods"),
)
def ts_var(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling variance with ``ddof=0``.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return sanitize_numeric(x.rolling(window, min_periods=min_periods).var(ddof=0))


@operator(
    name="ts_min",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Rolling minimum.",
    param_names=("window", "min_periods"),
)
def ts_min(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling minimum over ``[t - window + 1, t]``.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return sanitize_numeric(x.rolling(window, min_periods=min_periods).min())


@operator(
    name="ts_max",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Rolling maximum.",
    param_names=("window", "min_periods"),
)
def ts_max(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling maximum over ``[t - window + 1, t]``.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return sanitize_numeric(x.rolling(window, min_periods=min_periods).max())


@operator(
    name="ts_median",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Rolling median.",
    param_names=("window", "min_periods"),
)
def ts_median(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling median over ``[t - window + 1, t]``.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    # Benchmarked: pandas' C rolling median beats a np.nanmedian sliding-window
    # kernel by ~8x here, because masking the strided view forces a full copy.
    # Left as pandas deliberately.
    return sanitize_numeric(x.rolling(window, min_periods=min_periods).median())


# ---------------------------------------------------------------------------
# ts_rank — vectorised percentile rank of the current value in its window
# ---------------------------------------------------------------------------

def _ts_rank_kernel(
    values: np.ndarray, window: int, min_periods: int
) -> np.ndarray:
    """Percentile rank of the newest observation within each rolling window.

    Avoids sorting entirely. The tied group containing the current value occupies
    1-based positions ``less + 1 .. less + equal``, so its ``method="average"``
    rank is ``less + (equal + 1) / 2`` and the percentile rank is that over
    ``n_valid``. ``equal`` includes the current value itself. NaN entries in the
    window are excluded from both counts.
    """
    n_rows, n_cols = values.shape
    out = np.full((n_rows, n_cols), np.nan, dtype="float64")
    if n_rows < window:
        return out

    for read_start, read_stop, dst_start, src_start in rolling_blocks(n_rows, window):
        block = values[read_start:read_stop]
        win = sliding_windows(block, window)          # (m, n_cols, window)
        current = win[:, :, -1][:, :, None]           # newest observation
        valid = ~np.isnan(win)
        n_valid = np.count_nonzero(valid, axis=-1)

        with np.errstate(invalid="ignore"):
            less = np.count_nonzero((win < current) & valid, axis=-1)
            equal = np.count_nonzero((win == current) & valid, axis=-1)

        ranks = (less + (equal + 1) / 2.0) / np.where(n_valid > 0, n_valid, np.nan)

        bad = (n_valid < min_periods) | np.isnan(current[:, :, 0])
        ranks = np.where(bad, np.nan, ranks)

        out[dst_start:read_stop] = ranks[src_start:]
    return out


@operator(
    name="ts_rank",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="NOT_APPLICABLE",
    description="Percentile rank of the current value within its own window.",
    param_names=("window", "min_periods"),
)
def ts_rank(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rank the current value against its own trailing window.

    At each timestamp the current observation is ranked among the valid values in
    ``[t - window + 1, t]`` — a per-symbol measure of "how extreme is now versus
    recent history".

    Axis:
        Time-series per symbol.

    Ties:
        ``method="average"``.

    NaN behavior:
        NaN if the current observation is NaN, or if the window holds fewer than
        ``min_periods`` valid observations. NaN entries inside the window are
        excluded from the ranking rather than treated as extremes.

    Returns:
        DataFrame with the same labels; valid values lie in ``(0, 1]``.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return wrap_like(
        _ts_rank_kernel(to_float_array(x), window, min_periods), x
    )


# ---------------------------------------------------------------------------
# Lag-based operators
# ---------------------------------------------------------------------------

@operator(
    name="ts_delta",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Difference against the value `window` bars ago.",
    param_names=("window",),
)
def ts_delta(x: Matrix, window: int) -> Matrix:
    """Change over ``window`` bars.

    Formula:
        ``x[t] - x[t - window]``

    This is a lag difference, not a rolling aggregate: it uses exactly two
    observations.

    Axis:
        Time-series per symbol.

    Args:
        x: Input matrix.
        window: Positive integer lag.

    Returns:
        DataFrame with the same labels; the first ``window`` rows are NaN.

    Examples:
        ``[1, 2, 4, 7]`` with ``window=2`` gives ``[NaN, NaN, 3, 5]``.
    """
    window = validate_window(window)
    return sanitize_numeric(x - x.shift(window))


@operator(
    name="ts_return",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Simple return over `window` bars.",
    param_names=("window",),
)
def ts_return(x: Matrix, window: int) -> Matrix:
    """Simple return over ``window`` bars.

    Formula:
        ``x[t] / x[t - window] - 1``

    Uses guarded division, so a zero or near-zero lagged value yields NaN rather
    than ``+/-Inf``.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    lagged = x.shift(window)
    return sanitize_numeric(safe_div(x, lagged) - 1.0)


@operator(
    name="ts_log_return",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Log return over `window` bars.",
    param_names=("window",),
)
def ts_log_return(x: Matrix, window: int) -> Matrix:
    """Log return over ``window`` bars.

    Formula:
        ``log(x[t] / x[t - window])``

    NaN behavior:
        NaN when either the current or the lagged value is ``<= 0``, since the
        log of a non-positive ratio is undefined over the reals.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    current = x.to_numpy(dtype="float64")
    lagged = x.shift(window).to_numpy(dtype="float64")

    numerator = np.where(current > 0.0, current, np.nan)
    denominator = np.where(lagged > 0.0, lagged, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.log(numerator / denominator)
    return wrap_like(out, x)


@operator(
    name="ts_zscore",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Rolling z-score (ddof=0).",
    param_names=("window", "min_periods"),
)
def ts_zscore(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling z-score against the symbol's own recent history.

    Formula:
        ``(x[t] - rolling_mean[t]) / rolling_std[t]`` with ``ddof=0``.

    Axis:
        Time-series per symbol.

    Edge cases:
        A constant window has ``std == 0`` and yields NaN, not ``+/-Inf``
        (spec addendum A6).

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    roll = x.rolling(window, min_periods=min_periods)
    mean = roll.mean()
    std = roll.std(ddof=0)
    return safe_div(x - mean, std)


# ---------------------------------------------------------------------------
# ts_argmax / ts_argmin
# ---------------------------------------------------------------------------

def _ts_arg_kernel(
    values: np.ndarray, window: int, min_periods: int, *, maximum: bool
) -> np.ndarray:
    """Positional index of the window extremum.

    Convention (spec addendum A5): ``0`` is the oldest slot in the window and
    ``window - 1`` the newest (current) bar. Positions are relative to the full
    window including NaN slots; NaN is never selected. ``np.argmax`` returns the
    first occurrence, which gives the required oldest-wins tie policy directly.
    """
    n_rows, n_cols = values.shape
    out = np.full((n_rows, n_cols), np.nan, dtype="float64")
    if n_rows < window:
        return out

    fill = -np.inf if maximum else np.inf
    for read_start, read_stop, dst_start, src_start in rolling_blocks(n_rows, window):
        block = values[read_start:read_stop]
        win = sliding_windows(block, window)
        n_valid = np.count_nonzero(~np.isnan(win), axis=-1)

        filled = np.where(np.isnan(win), fill, win)
        idx = (np.argmax(filled, axis=-1) if maximum
               else np.argmin(filled, axis=-1)).astype("float64")
        idx = np.where(n_valid < min_periods, np.nan, idx)

        out[dst_start:read_stop] = idx[src_start:]
    return out


@operator(
    name="ts_argmax",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="NOT_APPLICABLE",
    description="Position of the rolling maximum inside the window.",
    param_names=("window", "min_periods"),
)
def ts_argmax(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Position of the maximum within the rolling window.

    Indexing convention::

        0          = oldest observation in the window
        window - 1 = newest observation (the current bar)

    A small value means the peak is recent history; a value near ``window - 1``
    means the peak is now.

    Axis:
        Time-series per symbol.

    Ties:
        First (oldest) occurrence wins.

    NaN behavior:
        NaN slots are never selected. Returns NaN when the window holds fewer
        than ``min_periods`` valid observations.

    Returns:
        DataFrame with the same labels, holding float-encoded positions.

    Examples:
        ``[1, 5, 3]`` with ``window=3`` gives ``1`` at the final timestamp.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return wrap_like(
        _ts_arg_kernel(to_float_array(x), window, min_periods, maximum=True), x
    )


@operator(
    name="ts_argmin",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="NOT_APPLICABLE",
    description="Position of the rolling minimum inside the window.",
    param_names=("window", "min_periods"),
)
def ts_argmin(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Position of the minimum within the rolling window.

    Same indexing and tie convention as :func:`ts_argmax`.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels, holding float-encoded positions.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return wrap_like(
        _ts_arg_kernel(to_float_array(x), window, min_periods, maximum=False), x
    )


# ---------------------------------------------------------------------------
# ts_decay_linear
# ---------------------------------------------------------------------------

def _ts_decay_linear_kernel(
    values: np.ndarray, window: int, min_periods: int
) -> np.ndarray:
    """Linearly weighted rolling mean, weights 1..window (newest heaviest).

    Implemented as two dot products so the whole operator is a pair of matrix
    multiplications rather than a Python-level rolling apply:

        numerator   = sum(w_k * v_k)  over valid k
        denominator = sum(w_k)        over valid k
    """
    n_rows, n_cols = values.shape
    out = np.full((n_rows, n_cols), np.nan, dtype="float64")
    if n_rows < window:
        return out

    weights = np.arange(1.0, window + 1.0, dtype="float64")

    for read_start, read_stop, dst_start, src_start in rolling_blocks(n_rows, window):
        block = values[read_start:read_stop]
        win = sliding_windows(block, window)
        valid = ~np.isnan(win)
        n_valid = np.count_nonzero(valid, axis=-1)

        filled = np.where(valid, win, 0.0)
        numerator = filled @ weights
        denominator = valid.astype("float64") @ weights

        with np.errstate(invalid="ignore", divide="ignore"):
            res = numerator / np.where(denominator > EPSILON, denominator, np.nan)
        res = np.where(n_valid < min_periods, np.nan, res)

        out[dst_start:read_stop] = res[src_start:]
    return out


@operator(
    name="ts_decay_linear",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Linearly weighted rolling mean, newest observation heaviest.",
    param_names=("window", "min_periods"),
)
def ts_decay_linear(
    x: Matrix, window: int, min_periods: int | None = None
) -> Matrix:
    """Linearly weighted rolling average.

    Weights rise linearly from the oldest to the newest observation::

        weights = [1, 2, ..., window]   # oldest -> newest

    Formula:
        ``sum(weights * values) / sum(weights)``

    Axis:
        Time-series per symbol.

    NaN behavior:
        If valid observations ``< min_periods`` the result is NaN. Otherwise the
        weighted average is taken over the valid observations only, normalised by
        the sum of *their* positional weights — so missing bars neither
        contribute nor bias the average.

    Returns:
        DataFrame with the same labels.

    Examples:
        ``[1, 2, 3]`` with ``window=3`` gives
        ``(1*1 + 2*2 + 3*3) / 6 = 14 / 6``.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return wrap_like(
        _ts_decay_linear_kernel(to_float_array(x), window, min_periods), x
    )


# ---------------------------------------------------------------------------
# ts_backfill
# ---------------------------------------------------------------------------

@operator(
    name="ts_backfill",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="PRESERVE",
    description="Fill gaps from the most recent valid past observation.",
    param_names=("window",),
)
def ts_backfill(x: Matrix, window: int) -> Matrix:
    """Fill missing values from the most recent valid *past* observation.

    At timestamp ``t`` only ``t-1, t-2, ..., t-window`` are searched. Future
    values are never used, so despite the name this is a forward-fill in time —
    it is called "backfill" because it looks backwards for a source.

    Window convention:
        Deliberately asymmetric with the rolling operators (spec addendum A9):
        rolling windows are ``[t-window+1, t]`` and include the current bar,
        whereas this searches ``[t-window, t-1]`` and excludes it, because the
        current bar is the NaN being filled.

    Axis:
        Time-series per symbol.

    Args:
        x: Input matrix.
        window: How many bars back a source value may come from.

    Returns:
        DataFrame with the same labels. Already-valid values pass through
        unchanged; gaps longer than ``window`` stay NaN.
    """
    window = validate_window(window)
    # limit=window caps the fill distance to the allowed lookback.
    return sanitize_numeric(x.ffill(limit=window))
