"""Cross-sectional operators.

Every operator here acts independently on each timestamp row ``X[t, :]`` and
never mixes values from different timestamps. NaN assets (out of universe, or
missing) are excluded from the statistics and stay NaN in the output.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .registry import operator
from .utils import (
    EPSILON,
    Matrix,
    sanitize_numeric,
    validate_quantiles,
)

__all__ = [
    "rank",
    "signed_rank",
    "zscore",
    "demean",
    "scale_l1",
    "scale_l2",
    "scale_maxabs",
    "winsorize",
]


def _row_divide(x: Matrix, denominator: pd.Series) -> Matrix:
    """Divide each row of ``x`` by a per-row scalar, guarding small values.

    A denominator at or below :data:`EPSILON` makes the whole row NaN — the
    natural cross-sectional analogue of :func:`~quantcards.operators.utils.safe_div`.
    """
    guarded = denominator.where(denominator.abs() > EPSILON)
    return sanitize_numeric(x.div(guarded, axis=0))


@operator(
    name="rank",
    category="CROSS_SECTIONAL",
    arity=1,
    axis="CROSS_SECTION",
    sign_behavior="NOT_APPLICABLE",
    description="Cross-sectional percentile rank.",
)
def rank(x: Matrix) -> Matrix:
    """Cross-sectional percentile rank at each timestamp.

    Formula:
        ``x.rank(axis=1, pct=True)``

    Axis:
        Cross-section — assets are ranked only against other assets active at
        the same timestamp.

    NaN behavior:
        NaN assets are excluded from the ranking and remain NaN.

    Ties:
        ``method="average"``.

    Returns:
        DataFrame with the same labels; valid values lie in ``(0, 1]``. Note the
        maximum is exactly 1.0 and the minimum is ``1 / n_valid``, not 0 — this
        is pandas percentile-rank convention and is deliberately not rescaled.

    Sign behavior:
        NOT_APPLICABLE — the original positive/negative structure is *not*
        preserved (a negative value can rank above 0.5). Use
        :func:`signed_rank` when direction must survive.

    Examples:
        A row of ``[1, 2, 3]`` becomes ``[1/3, 2/3, 1]``.
    """
    return sanitize_numeric(x.rank(axis=1, pct=True, method="average"))


@operator(
    name="signed_rank",
    category="CROSS_SECTIONAL",
    arity=1,
    axis="CROSS_SECTION",
    sign_behavior="PRESERVE",
    description="Direction-preserving cross-sectional rank.",
)
def signed_rank(x: Matrix) -> Matrix:
    """Cross-sectional rank that preserves long/short direction.

    Negatives and positives are ranked *within their own sign group*, so the
    output keeps the sign of the input while still being a normalised rank.

    Semantics::

        x < 0   ->  output in [-1, 0)
        x == 0  ->  output == 0
        x > 0   ->  output in (0, 1]
        NaN     ->  NaN

    Mapping:
        - negatives: ``-rank(|x_neg|, pct=True)`` — the most negative input maps
          to ``-1``.
        - positives: ``+rank(x_pos, pct=True)`` — the largest input maps to ``+1``.

    Axis:
        Cross-section.

    Ties:
        ``method="average"``, applied inside each sign group.

    Returns:
        DataFrame with the same labels.

    Sign behavior:
        PRESERVE.
    """
    values = x.to_numpy(dtype="float64")
    negative = pd.DataFrame(
        np.where(values < 0.0, -values, np.nan), index=x.index, columns=x.columns
    )
    positive = pd.DataFrame(
        np.where(values > 0.0, values, np.nan), index=x.index, columns=x.columns
    )

    neg_rank = negative.rank(axis=1, pct=True, method="average")
    pos_rank = positive.rank(axis=1, pct=True, method="average")

    out = np.where(values < 0.0, -neg_rank.to_numpy(dtype="float64"), np.nan)
    out = np.where(values > 0.0, pos_rank.to_numpy(dtype="float64"), out)
    out = np.where(values == 0.0, 0.0, out)
    # NaN inputs stay NaN (already NaN in `out` because none of the branches hit).
    return sanitize_numeric(pd.DataFrame(out, index=x.index, columns=x.columns))


@operator(
    name="zscore",
    category="CROSS_SECTIONAL",
    arity=1,
    axis="CROSS_SECTION",
    sign_behavior="INPUT_DEPENDENT",
    description="Cross-sectional standardisation.",
)
def zscore(x: Matrix) -> Matrix:
    """Cross-sectional z-score at each timestamp.

    Formula:
        ``(x - mean(x[t, :])) / std(x[t, :])`` with ``ddof=0``.

    Axis:
        Cross-section. NaN assets are excluded from mean and std.

    Edge cases:
        A constant row has ``std == 0``; the whole row becomes NaN rather than
        ``+/-Inf`` (spec addendum A6). A row with a single valid asset likewise
        yields NaN.

    Returns:
        DataFrame with the same labels.
    """
    mean = x.mean(axis=1, skipna=True)
    std = x.std(axis=1, ddof=0, skipna=True)
    return _row_divide(x.sub(mean, axis=0), std)


@operator(
    name="demean",
    category="CROSS_SECTIONAL",
    arity=1,
    axis="CROSS_SECTION",
    sign_behavior="INPUT_DEPENDENT",
    description="Subtract the cross-sectional mean.",
)
def demean(x: Matrix) -> Matrix:
    """Subtract the cross-sectional mean at each timestamp.

    Formula:
        ``x[t, i] - mean(x[t, :])``

    This is the canonical dollar-neutrality transform: each row sums to zero
    over its valid entries.

    Axis:
        Cross-section. NaN assets are excluded from the mean and stay NaN.

    Returns:
        DataFrame with the same labels.

    Examples:
        A row of ``[1, 2, 3]`` becomes ``[-1, 0, 1]``.
    """
    return sanitize_numeric(x.sub(x.mean(axis=1, skipna=True), axis=0))


@operator(
    name="scale_l1",
    category="CROSS_SECTIONAL",
    arity=1,
    axis="CROSS_SECTION",
    sign_behavior="INPUT_DEPENDENT",
    description="Scale each row to unit L1 norm.",
)
def scale_l1(x: Matrix) -> Matrix:
    """Scale each timestamp to unit gross exposure.

    Formula:
        ``x / sum(|x[t, :]|)``

    Axis:
        Cross-section.

    Edge cases:
        A zero (or near-zero) L1 norm makes the row NaN.

    Returns:
        DataFrame with the same labels.

    Examples:
        A row of ``[-2, 1, 3]`` has absolute sum 6 and becomes
        ``[-2/6, 1/6, 3/6]``.
    """
    return _row_divide(x, x.abs().sum(axis=1, skipna=True))


@operator(
    name="scale_l2",
    category="CROSS_SECTIONAL",
    arity=1,
    axis="CROSS_SECTION",
    sign_behavior="INPUT_DEPENDENT",
    description="Scale each row to unit L2 norm.",
)
def scale_l2(x: Matrix) -> Matrix:
    """Scale each timestamp to unit Euclidean norm.

    Formula:
        ``x / sqrt(sum(x[t, :] ** 2))``

    Axis:
        Cross-section.

    Edge cases:
        A zero norm makes the row NaN.

    Returns:
        DataFrame with the same labels.
    """
    with np.errstate(over="ignore", invalid="ignore"):
        norm = np.sqrt(x.pow(2).sum(axis=1, skipna=True))
    return _row_divide(x, norm)


@operator(
    name="scale_maxabs",
    category="CROSS_SECTIONAL",
    arity=1,
    axis="CROSS_SECTION",
    sign_behavior="INPUT_DEPENDENT",
    description="Scale each row by its largest absolute value.",
)
def scale_maxabs(x: Matrix) -> Matrix:
    """Scale each timestamp so the largest absolute exposure is 1.

    Formula:
        ``x / max(|x[t, :]|)``

    Axis:
        Cross-section.

    Edge cases:
        An all-zero row makes the row NaN.

    Returns:
        DataFrame with the same labels; valid values lie in ``[-1, 1]``.
    """
    return _row_divide(x, x.abs().max(axis=1, skipna=True))


@operator(
    name="winsorize",
    category="CROSS_SECTIONAL",
    arity=1,
    axis="CROSS_SECTION",
    sign_behavior="INPUT_DEPENDENT",
    description="Clip each row at cross-sectional quantiles.",
    param_names=("lower_q", "upper_q"),
)
def winsorize(x: Matrix, lower_q: float = 0.01, upper_q: float = 0.99) -> Matrix:
    """Clip cross-sectional outliers at the given quantiles.

    Per timestamp, values below the ``lower_q`` quantile are raised to it and
    values above the ``upper_q`` quantile are lowered to it.

    Axis:
        Cross-section. NaN assets are excluded from the quantile estimate and
        stay NaN.

    Interpolation:
        pandas default ``"linear"``, so the clip bounds are interpolated between
        order statistics rather than snapped to an observed value.

    Args:
        x: Input matrix.
        lower_q: Lower quantile, ``>= 0``.
        upper_q: Upper quantile, ``<= 1`` and strictly greater than ``lower_q``.

    Returns:
        DataFrame with the same labels.

    Raises:
        ValueError: If the quantiles violate ``0 <= lower_q < upper_q <= 1``.
    """
    lower_q, upper_q = validate_quantiles(lower_q, upper_q)
    values = x.to_numpy(dtype="float64")

    # NumPy's row-wise nanquantile is ~50x faster than DataFrame.quantile(axis=1),
    # which the benchmark harness showed dominating the whole library. Rows with
    # no valid data are excluded to avoid an all-NaN-slice warning.
    has_any = np.isfinite(values).any(axis=1)
    bounds = np.full((values.shape[0], 2), np.nan, dtype="float64")
    if has_any.any():
        bounds[has_any] = np.nanquantile(
            values[has_any], [lower_q, upper_q], axis=1, method="linear"
        ).T

    lower = bounds[:, 0][:, None]
    upper = bounds[:, 1][:, None]
    clipped = np.clip(values, lower, upper)
    # np.clip would turn NaN bounds into NaN output; restore untouched rows.
    clipped = np.where(np.isnan(lower) | np.isnan(upper), values, clipped)
    return sanitize_numeric(
        pd.DataFrame(clipped, index=x.index, columns=x.columns)
    )
