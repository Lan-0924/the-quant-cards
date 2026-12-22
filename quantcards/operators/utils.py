"""Shared validation, numerical-safety and array helpers.

Every operator routes its parameter checks and its denominator guards through
this module, so the numerical policy of the whole library lives in one place.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

#: Shared denominator / variance guard. See spec addendum A6: a single absolute
#: epsilon is used for *all* division and variance checks.
EPSILON: float = 1e-12

#: Chunk size (rows) used when a kernel must materialise a sliding-window view.
#: A ``(n_rows, window)`` temporary at full history would be far too large, so
#: window kernels process the time axis in overlapping blocks.
_CHUNK_ROWS: int = 500

Matrix = pd.DataFrame


# ---------------------------------------------------------------------------
# Parameter validation
# ---------------------------------------------------------------------------

def validate_window(window: Any, name: str = "window") -> int:
    """Validate a rolling/lag window.

    Strict by design: strings and floats are rejected rather than coerced, so a
    typo in a search-space config fails loudly instead of silently changing an
    alpha's meaning.

    Raises:
        TypeError: If ``window`` is not an integer (bool and float included).
        ValueError: If ``window`` is not positive.
    """
    if isinstance(window, bool) or not isinstance(window, (int, np.integer)):
        raise TypeError(f"{name} must be an int, got {type(window).__name__}")
    window = int(window)
    if window <= 0:
        raise ValueError(f"{name} must be > 0, got {window}")
    return window


def validate_min_periods(window: int, min_periods: Any = None) -> int:
    """Resolve and validate ``min_periods`` against ``window``.

    Defaults to ``window`` — the safe baseline, so an incomplete window never
    pretends to carry full history.

    Raises:
        TypeError: If ``min_periods`` is not an integer.
        ValueError: If outside ``1 <= min_periods <= window``.
    """
    if min_periods is None:
        return window
    if isinstance(min_periods, bool) or not isinstance(min_periods, (int, np.integer)):
        raise TypeError(
            f"min_periods must be an int or None, got {type(min_periods).__name__}"
        )
    min_periods = int(min_periods)
    if not 1 <= min_periods <= window:
        raise ValueError(
            f"min_periods must satisfy 1 <= min_periods <= window={window}, "
            f"got {min_periods}"
        )
    return min_periods


def validate_quantiles(lower_q: float, upper_q: float) -> tuple[float, float]:
    """Validate a quantile pair for winsorisation.

    Raises:
        TypeError: If either bound is not a real number.
        ValueError: If not ``0 <= lower_q < upper_q <= 1``.
    """
    for label, value in (("lower_q", lower_q), ("upper_q", upper_q)):
        if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
            raise TypeError(f"{label} must be a number, got {type(value).__name__}")
    lower_q, upper_q = float(lower_q), float(upper_q)
    if not 0.0 <= lower_q < upper_q <= 1.0:
        raise ValueError(
            f"quantiles must satisfy 0 <= lower_q < upper_q <= 1, "
            f"got lower_q={lower_q}, upper_q={upper_q}"
        )
    return lower_q, upper_q


def validate_clip_bounds(lower: float, upper: float) -> tuple[float, float]:
    """Validate clip bounds.

    Raises:
        TypeError: If either bound is not a real number.
        ValueError: If ``lower > upper``.
    """
    for label, value in (("lower", lower), ("upper", upper)):
        if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
            raise TypeError(f"{label} must be a number, got {type(value).__name__}")
    lower, upper = float(lower), float(upper)
    if lower > upper:
        raise ValueError(f"lower must be <= upper, got lower={lower}, upper={upper}")
    return lower, upper


# validate_matrix moved to shared.data.validation (data-entry contract); re-exported here.
from shared.data.validation import validate_matrix  # noqa: E402,F401


# ---------------------------------------------------------------------------
# Numerical safety
# ---------------------------------------------------------------------------

def sanitize_numeric(x: Matrix) -> Matrix:
    """Map ``+/-Inf`` to NaN, preserving labels and existing NaN.

    Returns a new object; the input is never mutated.
    """
    values = np.asarray(x.to_numpy(dtype="float64", copy=True))
    values[~np.isfinite(values)] = np.nan
    return pd.DataFrame(values, index=x.index, columns=x.columns)


def sanitize_array(values: np.ndarray) -> np.ndarray:
    """Array-level counterpart of :func:`sanitize_numeric` (copies)."""
    out = np.array(values, dtype="float64", copy=True)
    out[~np.isfinite(out)] = np.nan
    return out


def safe_div(
    x: Matrix | float,
    y: Matrix | float,
    epsilon: float = EPSILON,
) -> Matrix:
    """Divide with a NaN guard on small denominators.

    Policy (spec addendum A6)::

        |y| <= epsilon  ->  NaN
        otherwise       ->  x / y

    Accepts DataFrame/DataFrame, DataFrame/scalar and scalar/DataFrame. Two
    DataFrames are aligned with an outer join, so non-overlapping labels become
    NaN rather than silently disappearing.
    """
    if epsilon < 0:
        raise ValueError(f"epsilon must be >= 0, got {epsilon}")

    if isinstance(x, pd.DataFrame) and isinstance(y, pd.DataFrame):
        x, y = x.align(y, join="outer")

    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        if isinstance(y, pd.DataFrame):
            denom = y.where(y.abs() > epsilon)
        else:
            denom = float(y) if abs(float(y)) > epsilon else np.nan
        result = x / denom

    if not isinstance(result, pd.DataFrame):
        # scalar / scalar — only reachable if both args were scalars.
        raise TypeError("safe_div requires at least one DataFrame argument")
    return sanitize_numeric(result)


def align_binary(
    x: Matrix | float,
    y: Matrix | float,
) -> tuple[Matrix | float, Matrix | float]:
    """Align two binary-operator operands.

    Policy (spec section 13): pandas-native outer join, so the result carries the
    union of labels and non-overlapping entries become NaN.
    """
    if isinstance(x, pd.DataFrame) and isinstance(y, pd.DataFrame):
        return x.align(y, join="outer")
    return x, y


def require_dataframe_operand(x: Any, y: Any, op: str) -> None:
    """Ensure at least one operand of a binary operator is a DataFrame."""
    if not isinstance(x, pd.DataFrame) and not isinstance(y, pd.DataFrame):
        raise TypeError(f"{op}: at least one operand must be a DataFrame")


# ---------------------------------------------------------------------------
# Frame <-> array plumbing for NumPy kernels
# ---------------------------------------------------------------------------

def to_float_array(x: Matrix) -> np.ndarray:
    """Extract a 2-D float64 array from a DataFrame (always a copy)."""
    return np.asarray(x.to_numpy(dtype="float64", copy=True))


def wrap_like(values: np.ndarray, template: Matrix) -> Matrix:
    """Rebuild a DataFrame with ``template``'s labels, sanitising non-finites."""
    out = np.asarray(values, dtype="float64")
    if out.shape != template.shape:
        raise ValueError(
            f"kernel returned shape {out.shape}, expected {template.shape}"
        )
    out = np.where(np.isfinite(out), out, np.nan)
    return pd.DataFrame(out, index=template.index, columns=template.columns)


def rolling_blocks(n_rows: int, window: int, chunk: int = _CHUNK_ROWS):
    """Yield blocks for chunked sliding-window work.

    A sliding-window reduction materialises an ``(n_rows, window)`` temporary.
    At full 5m history that is far too large, so kernels iterate over blocks
    that overlap by ``window - 1`` rows and keep only the rows they own.

    The first ``window - 1`` rows of the whole array can never have a complete
    window, so they are never written and stay at the caller's fill value.

    Yields:
        ``(read_start, read_stop, dst_start, src_start)`` such that a kernel
        computing ``results`` from ``values[read_start:read_stop]`` writes::

            out[dst_start:read_stop] = results[src_start:]
    """
    if n_rows <= 0 or n_rows < window:
        return
    step = max(chunk, window)
    write_start = 0
    while write_start < n_rows:
        write_stop = min(write_start + step, n_rows)
        read_start = max(0, write_start - window + 1)
        # Absolute row of the first complete window inside this block.
        first_complete = read_start + window - 1
        dst_start = max(write_start, first_complete)
        if dst_start < write_stop:
            yield read_start, write_stop, dst_start, dst_start - first_complete
        write_start = write_stop


def sliding_windows(values: np.ndarray, window: int) -> np.ndarray:
    """Sliding windows along axis 0.

    Args:
        values: 2-D array ``(n_rows, n_cols)``.
        window: Window length.

    Returns:
        Array of shape ``(n_rows - window + 1, n_cols, window)``. This is a
        *view*; any reduction over the last axis materialises memory.
    """
    return sliding_window_view(values, window, axis=0)


def valid_counts(windows: np.ndarray) -> np.ndarray:
    """Count non-NaN entries along the trailing window axis."""
    return np.count_nonzero(~np.isnan(windows), axis=-1)
