"""Element-wise mathematical operators.

Every operator here acts independently on each ``X[t, i]`` cell, preserves the
input's index and columns, and never mutates its input.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .registry import operator
from .utils import (
    EPSILON,
    Matrix,
    align_binary,
    require_dataframe_operand,
    safe_div,
    sanitize_numeric,
    validate_clip_bounds,
)

__all__ = [
    "neg",
    "absolute",
    "sign",
    "sqrt",
    "signed_sqrt",
    "log",
    "signed_log1p",
    "exp",
    "square",
    "power",
    "clip",
    "add",
    "sub",
    "mul",
    "div",
]


# ---------------------------------------------------------------------------
# Unary
# ---------------------------------------------------------------------------

@operator(
    name="neg",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="INVERT",
    description="Arithmetic negation.",
)
def neg(x: Matrix) -> Matrix:
    """Negate every element.

    Formula:
        ``-x``

    Axis:
        Element-wise.

    Args:
        x: DataFrame indexed by timestamp with symbols as columns.

    Returns:
        DataFrame with the same index and columns as ``x``. NaN stays NaN.

    Sign behavior:
        INVERT — long/short direction is reversed.

    Examples:
        >>> neg(pd.DataFrame({"A": [1.0, -2.0]}))["A"].tolist()
        [-1.0, 2.0]
    """
    return sanitize_numeric(-x)


@operator(
    name="abs",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="DESTROY",
    description="Absolute value.",
)
def absolute(x: Matrix) -> Matrix:
    """Absolute value of every element.

    Named ``absolute`` in Python to avoid shadowing the builtin ``abs``; the
    registry name remains ``"abs"`` (spec addendum A3).

    Formula:
        ``|x|``

    Axis:
        Element-wise.

    Returns:
        DataFrame with the same labels. NaN stays NaN.

    Sign behavior:
        DESTROY — direction cannot be recovered.
    """
    return sanitize_numeric(x.abs())


@operator(
    name="sign",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="PRESERVE",
    description="Sign as -1 / 0 / +1.",
)
def sign(x: Matrix) -> Matrix:
    """Sign of every element.

    Formula::

        -1  if x < 0
         0  if x == 0
        +1  if x > 0
        NaN if x is NaN

    Axis:
        Element-wise.

    Returns:
        DataFrame with the same labels. ``np.sign`` already propagates NaN.

    Sign behavior:
        PRESERVE.
    """
    return sanitize_numeric(pd.DataFrame(
        np.sign(x.to_numpy(dtype="float64")), index=x.index, columns=x.columns
    ))


@operator(
    name="sqrt",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Square root; negative input yields NaN.",
)
def sqrt(x: Matrix) -> Matrix:
    """Square root.

    Formula:
        ``sqrt(x)``

    NaN behavior:
        ``x < 0 -> NaN`` — complex results are never produced.

    Axis:
        Element-wise.

    Returns:
        DataFrame with the same labels.
    """
    values = x.to_numpy(dtype="float64")
    with np.errstate(invalid="ignore"):
        out = np.where(values < 0.0, np.nan, np.sqrt(np.where(values < 0.0, np.nan, values)))
    return sanitize_numeric(pd.DataFrame(out, index=x.index, columns=x.columns))


@operator(
    name="signed_sqrt",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="PRESERVE",
    description="Direction-preserving square-root compression.",
)
def signed_sqrt(x: Matrix) -> Matrix:
    """Square-root compression that keeps the original direction.

    Formula:
        ``sign(x) * sqrt(|x|)``

    Axis:
        Element-wise.

    Returns:
        DataFrame with the same labels.

    Sign behavior:
        PRESERVE.

    Examples:
        ``signed_sqrt(-4) == -2``, ``signed_sqrt(0) == 0``, ``signed_sqrt(9) == 3``.
    """
    values = x.to_numpy(dtype="float64")
    with np.errstate(invalid="ignore"):
        out = np.sign(values) * np.sqrt(np.abs(values))
    return sanitize_numeric(pd.DataFrame(out, index=x.index, columns=x.columns))


@operator(
    name="log",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Natural logarithm; non-positive input yields NaN.",
)
def log(x: Matrix) -> Matrix:
    """Natural logarithm.

    Formula:
        ``ln(x)``

    NaN behavior:
        ``x <= 0 -> NaN`` (so ``log(0)`` is NaN, not ``-Inf``).

    Axis:
        Element-wise.

    Returns:
        DataFrame with the same labels.
    """
    values = x.to_numpy(dtype="float64")
    safe = np.where(values > 0.0, values, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.log(safe)
    return sanitize_numeric(pd.DataFrame(out, index=x.index, columns=x.columns))


@operator(
    name="signed_log1p",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="PRESERVE",
    description="Direction-preserving log compression.",
)
def signed_log1p(x: Matrix) -> Matrix:
    """Log compression that keeps the original direction.

    Formula:
        ``sign(x) * log1p(|x|)``

    Defined for every real input, which makes it the preferred compressor for
    long/short signals with heavy tails.

    Axis:
        Element-wise.

    Returns:
        DataFrame with the same labels.

    Sign behavior:
        PRESERVE.
    """
    values = x.to_numpy(dtype="float64")
    with np.errstate(invalid="ignore"):
        out = np.sign(values) * np.log1p(np.abs(values))
    return sanitize_numeric(pd.DataFrame(out, index=x.index, columns=x.columns))


@operator(
    name="exp",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Exponential; overflow sanitised to NaN.",
)
def exp(x: Matrix) -> Matrix:
    """Exponential.

    Formula:
        ``e ** x``

    Edge cases:
        Overflow produces ``+Inf``, which is sanitised to NaN.

    Axis:
        Element-wise.

    Returns:
        DataFrame with the same labels.
    """
    with np.errstate(over="ignore", invalid="ignore"):
        out = np.exp(x.to_numpy(dtype="float64"))
    return sanitize_numeric(pd.DataFrame(out, index=x.index, columns=x.columns))


@operator(
    name="square",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="DESTROY",
    description="Square.",
)
def square(x: Matrix) -> Matrix:
    """Square every element.

    Formula:
        ``x ** 2``

    Axis:
        Element-wise.

    Returns:
        DataFrame with the same labels. Overflow is sanitised to NaN.

    Sign behavior:
        DESTROY.
    """
    with np.errstate(over="ignore", invalid="ignore"):
        out = np.square(x.to_numpy(dtype="float64"))
    return sanitize_numeric(pd.DataFrame(out, index=x.index, columns=x.columns))


@operator(
    name="power",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Raise to a scalar exponent.",
    param_names=("exponent",),
)
def power(x: Matrix, exponent: float) -> Matrix:
    """Raise every element to a scalar power.

    Formula:
        ``x ** exponent``

    NaN behavior:
        A negative base with a fractional exponent is undefined over the reals
        and yields NaN. Overflow is sanitised to NaN.

    Args:
        x: Input matrix.
        exponent: Scalar exponent.

    Returns:
        DataFrame with the same labels.

    Raises:
        TypeError: If ``exponent`` is not a real number.
    """
    if isinstance(exponent, bool) or not isinstance(
        exponent, (int, float, np.number)
    ):
        raise TypeError(
            f"exponent must be a number, got {type(exponent).__name__}"
        )
    exponent = float(exponent)
    values = x.to_numpy(dtype="float64")

    if not float(exponent).is_integer():
        # Negative base ** fractional exponent has no real value.
        values = np.where(values < 0.0, np.nan, values)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        out = np.power(values, exponent)
    return sanitize_numeric(pd.DataFrame(out, index=x.index, columns=x.columns))


@operator(
    name="clip",
    category="MATHEMATICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Clamp values into [lower, upper].",
    param_names=("lower", "upper"),
)
def clip(x: Matrix, lower: float, upper: float) -> Matrix:
    """Clamp every element into ``[lower, upper]``.

    Formula:
        ``min(max(x, lower), upper)``

    Axis:
        Element-wise.

    Args:
        x: Input matrix.
        lower: Lower bound.
        upper: Upper bound, must be ``>= lower``.

    Returns:
        DataFrame with the same labels. NaN stays NaN.

    Raises:
        ValueError: If ``lower > upper``.
    """
    lower, upper = validate_clip_bounds(lower, upper)
    return sanitize_numeric(x.clip(lower=lower, upper=upper))


# ---------------------------------------------------------------------------
# Binary
# ---------------------------------------------------------------------------

@operator(
    name="add",
    category="MATHEMATICAL",
    arity=2,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Element-wise addition.",
)
def add(x: Matrix | float, y: Matrix | float) -> Matrix:
    """Add two matrices, or a matrix and a scalar.

    Formula:
        ``x + y``

    Alignment:
        Two DataFrames are aligned with an outer join; the result carries the
        union of labels and non-overlapping entries become NaN.

    Returns:
        DataFrame.

    Raises:
        TypeError: If neither operand is a DataFrame.
    """
    require_dataframe_operand(x, y, "add")
    left, right = align_binary(x, y)
    return sanitize_numeric(left + right)


@operator(
    name="sub",
    category="MATHEMATICAL",
    arity=2,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Element-wise subtraction.",
)
def sub(x: Matrix | float, y: Matrix | float) -> Matrix:
    """Subtract ``y`` from ``x``.

    Formula:
        ``x - y``

    Alignment:
        Outer join, as :func:`add`.

    Returns:
        DataFrame.
    """
    require_dataframe_operand(x, y, "sub")
    left, right = align_binary(x, y)
    return sanitize_numeric(left - right)


@operator(
    name="mul",
    category="MATHEMATICAL",
    arity=2,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Element-wise multiplication.",
)
def mul(x: Matrix | float, y: Matrix | float) -> Matrix:
    """Multiply two matrices, or a matrix and a scalar.

    Formula:
        ``x * y``

    Alignment:
        Outer join, as :func:`add`.

    Returns:
        DataFrame. Overflow is sanitised to NaN.
    """
    require_dataframe_operand(x, y, "mul")
    left, right = align_binary(x, y)
    with np.errstate(over="ignore", invalid="ignore"):
        return sanitize_numeric(left * right)


@operator(
    name="div",
    category="MATHEMATICAL",
    arity=2,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Element-wise division guarded against small denominators.",
    param_names=("epsilon",),
)
def div(
    x: Matrix | float,
    y: Matrix | float,
    epsilon: float = EPSILON,
) -> Matrix:
    """Divide ``x`` by ``y`` with a NaN guard on small denominators.

    Formula::

        |y| <= epsilon  ->  NaN
        otherwise       ->  x / y

    Division never produces ``+/-Inf``.

    Alignment:
        Outer join, as :func:`add`.

    Args:
        x: Numerator.
        y: Denominator.
        epsilon: Denominator magnitude at or below which the result is NaN.

    Returns:
        DataFrame.
    """
    require_dataframe_operand(x, y, "div")
    return safe_div(x, y, epsilon=epsilon)
