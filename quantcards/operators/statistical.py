"""Rolling statistical operators.

Binary operators here are **pairwise by symbol through time**: BTC is compared
with BTC, ETH with ETH. Cross-symbol statistics are never computed.

NaN policy (spec addendum A4): only observations where *both* inputs are valid
are used, and ``min_periods`` counts complete pairs.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from .registry import operator
from .utils import (
    _CHUNK_ROWS,
    EPSILON,
    Matrix,
    safe_div,
    sanitize_array,
    sanitize_numeric,
    validate_min_periods,
    validate_window,
    wrap_like,
)

__all__ = [
    "ts_corr",
    "ts_cov",
    "ts_beta",
    "ts_regression_residual",
    "ts_skew",
    "ts_kurtosis",
]


def _pairwise_moments_kernel(
    x: np.ndarray,
    y: np.ndarray,
    window: int,
    min_periods: int,
    chunk: int = _CHUNK_ROWS,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Sliding-window pairwise moments over 2-D float64 arrays.

    Uses a numerically stable two-pass centered formulation:
        dx = x - mean_x
        dy = y - mean_y
        cov = sum(dx * dy) / n
        var_x = sum(dx^2) / n
        var_y = sum(dy^2) / n

    This eliminates catastrophic cancellation in Cov(X, Y) = E[XY] - E[X]E[Y]
    when E[XY] approx E[X]E[Y] (HIGH-01).
    """
    n_rows, n_cols = x.shape
    out_count = np.full((n_rows, n_cols), np.nan, dtype="float64")
    out_mean_x = np.full((n_rows, n_cols), np.nan, dtype="float64")
    out_mean_y = np.full((n_rows, n_cols), np.nan, dtype="float64")
    out_var_x = np.full((n_rows, n_cols), np.nan, dtype="float64")
    out_var_y = np.full((n_rows, n_cols), np.nan, dtype="float64")
    out_cov = np.full((n_rows, n_cols), np.nan, dtype="float64")

    if n_rows == 0 or n_cols == 0:
        return out_count, out_mean_x, out_mean_y, out_var_x, out_var_y, out_cov

    step = max(chunk, window)
    for t_start in range(0, n_rows, step):
        t_stop = min(t_start + step, n_rows)
        if t_start == 0:
            pad_top = window - 1
            bx = np.pad(x[:t_stop], ((pad_top, 0), (0, 0)), constant_values=np.nan)
            by = np.pad(y[:t_stop], ((pad_top, 0), (0, 0)), constant_values=np.nan)
        else:
            bx = x[t_start - window + 1 : t_stop]
            by = y[t_start - window + 1 : t_stop]

        win_x = sliding_window_view(bx, window, axis=0)
        win_y = sliding_window_view(by, window, axis=0)

        valid = (~np.isnan(win_x)) & (~np.isnan(win_y))
        counts = np.count_nonzero(valid, axis=-1).astype("float64")

        sum_x = np.where(valid, win_x, 0.0).sum(axis=-1)
        sum_y = np.where(valid, win_y, 0.0).sum(axis=-1)

        enough = counts >= min_periods
        safe_counts = np.where(enough, counts, np.nan)

        mean_x = sum_x / safe_counts
        mean_y = sum_y / safe_counts

        dx = win_x - mean_x[:, :, None]
        dy = win_y - mean_y[:, :, None]

        cov = np.where(valid, dx * dy, 0.0).sum(axis=-1) / safe_counts
        var_x = np.where(valid, dx * dx, 0.0).sum(axis=-1) / safe_counts
        var_y = np.where(valid, dy * dy, 0.0).sum(axis=-1) / safe_counts

        out_count[t_start:t_stop] = counts
        out_mean_x[t_start:t_stop] = mean_x
        out_mean_y[t_start:t_stop] = mean_y
        out_var_x[t_start:t_stop] = var_x
        out_var_y[t_start:t_stop] = var_y
        out_cov[t_start:t_stop] = cov

    return out_count, out_mean_x, out_mean_y, out_var_x, out_var_y, out_cov


def _pairwise_moments(
    x: Matrix,
    y: Matrix,
    window: int,
    min_periods: int,
) -> tuple[Matrix, Matrix, Matrix, Matrix, Matrix, Matrix]:
    """Rolling pairwise-complete moments of ``x`` and ``y``.

    Masks each input wherever the other is NaN, so all six moments are computed
    over exactly the same set of complete pairs. Returns
    ``(count, mean_x, mean_y, var_x, var_y, cov)`` with ``ddof=0``, all NaN
    where complete pairs are below ``min_periods``.

    Uses a numerically stable two-pass centered formulation to prevent
    catastrophic cancellation (HIGH-01).
    """
    left, right = x.align(y, join="outer")
    x_arr = sanitize_array(left.to_numpy(dtype="float64"))
    y_arr = sanitize_array(right.to_numpy(dtype="float64"))

    count, mean_x, mean_y, var_x, var_y, cov = _pairwise_moments_kernel(
        x_arr, y_arr, window, min_periods
    )

    return (
        wrap_like(count, left),
        wrap_like(mean_x, left),
        wrap_like(mean_y, left),
        wrap_like(var_x, left),
        wrap_like(var_y, left),
        wrap_like(cov, left),
    )


@operator(
    name="ts_corr",
    category="STATISTICAL",
    arity=2,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="NOT_APPLICABLE",
    description="Rolling Pearson correlation, pairwise by symbol.",
    param_names=("window", "min_periods"),
)
def ts_corr(
    x: Matrix, y: Matrix, window: int, min_periods: int | None = None
) -> Matrix:
    """Rolling Pearson correlation between ``x`` and ``y``, per symbol.

    Formula:
        ``cov(x, y) / (std(x) * std(y))`` over ``[t - window + 1, t]``.

    Axis:
        Time-series, pairwise by symbol. Never cross-symbol.

    NaN behavior:
        Pairwise-complete observations only; ``min_periods`` counts complete
        pairs. NaN when either series is constant over the window (correlation
        undefined).

    Returns:
        DataFrame with the union of labels; values clipped to ``[-1, 1]`` to
        absorb floating-point overshoot.

    Sign behavior:
        NOT_APPLICABLE.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    _, _, _, var_x, var_y, cov = _pairwise_moments(x, y, window, min_periods)

    with np.errstate(invalid="ignore"):
        denominator = np.sqrt(var_x * var_y)
    result = safe_div(cov, denominator)
    return sanitize_numeric(result.clip(lower=-1.0, upper=1.0))


@operator(
    name="ts_cov",
    category="STATISTICAL",
    arity=2,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="NOT_APPLICABLE",
    description="Rolling covariance (ddof=0), pairwise by symbol.",
    param_names=("window", "min_periods"),
)
def ts_cov(
    x: Matrix, y: Matrix, window: int, min_periods: int | None = None
) -> Matrix:
    """Rolling covariance between ``x`` and ``y``, per symbol, with ``ddof=0``.

    Axis:
        Time-series, pairwise by symbol.

    NaN behavior:
        Pairwise-complete observations only.

    Returns:
        DataFrame with the union of labels.

    Sign behavior:
        NOT_APPLICABLE.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    _, _, _, _, _, cov = _pairwise_moments(x, y, window, min_periods)
    return sanitize_numeric(cov)


@operator(
    name="ts_beta",
    category="STATISTICAL",
    arity=2,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="NOT_APPLICABLE",
    description="Rolling OLS slope of x on y, pairwise by symbol.",
    param_names=("window", "min_periods"),
)
def ts_beta(
    x: Matrix, y: Matrix, window: int, min_periods: int | None = None
) -> Matrix:
    """Rolling OLS slope of ``x`` regressed on ``y``, per symbol.

    Formula:
        ``cov(x, y) / var(y)``

    Axis:
        Time-series, pairwise by symbol.

    Edge cases:
        ``var(y) <= EPSILON`` yields NaN (guarded division). Because the guard is
        an absolute epsilon, a genuinely tiny-variance regressor returns NaN
        slightly earlier than a relative tolerance would — accepted for v1.

    Returns:
        DataFrame with the union of labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    _, _, _, _, var_y, cov = _pairwise_moments(x, y, window, min_periods)
    return safe_div(cov, var_y)


@operator(
    name="ts_regression_residual",
    category="STATISTICAL",
    arity=2,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Residual of a rolling OLS of x on y.",
    param_names=("window", "min_periods"),
)
def ts_regression_residual(
    x: Matrix, y: Matrix, window: int, min_periods: int | None = None
) -> Matrix:
    """Residual of the current bar from a rolling OLS of ``x`` on ``y``.

    Model, fitted per symbol on the trailing window only::

        x = alpha + beta * y + residual

    Then::

        residual[t] = x[t] - (alpha[t] + beta[t] * y[t])

    This isolates the part of ``x`` unexplained by ``y`` — the standard way to
    neutralise one feature against another.

    Implementation:
        Closed form from rolling moments (``beta = cov / var``,
        ``alpha = mean_x - beta * mean_y``), so no per-window least-squares solve
        is performed. Fully vectorised and free of look-ahead: every moment is
        right-aligned on ``[t - window + 1, t]``.

    Axis:
        Time-series, pairwise by symbol.

    NaN behavior:
        Pairwise-complete observations only; NaN when complete pairs are below
        ``min_periods`` or when ``var(y) <= EPSILON`` (regression undefined).

    Returns:
        DataFrame with the union of labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    left, right = x.align(y, join="outer")
    _, mean_x, mean_y, _, var_y, cov = _pairwise_moments(
        left, right, window, min_periods
    )

    beta = safe_div(cov, var_y)
    alpha = mean_x - beta * mean_y
    return sanitize_numeric(left - (alpha + beta * right))


@operator(
    name="ts_skew",
    category="STATISTICAL",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Rolling skewness (sample, bias-corrected).",
    param_names=("window", "min_periods"),
)
def ts_skew(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling skewness.

    Convention:
        pandas ``rolling().skew()`` — the **sample** (bias-corrected, Fisher-
        Pearson adjusted) skewness. A symmetric window gives ``0``. Requires at
        least 3 valid observations, so ``min_periods < 3`` still yields NaN early
        on.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return sanitize_numeric(x.rolling(window, min_periods=min_periods).skew())


@operator(
    name="ts_kurtosis",
    category="STATISTICAL",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
    description="Rolling excess kurtosis (sample, bias-corrected).",
    param_names=("window", "min_periods"),
)
def ts_kurtosis(x: Matrix, window: int, min_periods: int | None = None) -> Matrix:
    """Rolling **excess** kurtosis.

    Convention:
        pandas ``rolling().kurt()`` — sample excess kurtosis, so a normal
        distribution gives approximately ``0`` (not ``3``). Requires at least 4
        valid observations.

    Axis:
        Time-series per symbol.

    Returns:
        DataFrame with the same labels.
    """
    window = validate_window(window)
    min_periods = validate_min_periods(window, min_periods)
    return sanitize_numeric(x.rolling(window, min_periods=min_periods).kurt())
