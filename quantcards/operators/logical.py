"""Logical and conditional operators.

All operators in this module return **float64** with a three-valued encoding
(spec addendum A1)::

    1.0  = true
    0.0  = false
    NaN  = unknown (an input was NaN)

Rationale: pandas comparisons return ``bool`` dtype, where ``NaN > 1`` silently
becomes ``False``. Under a dynamic universe that would turn "asset not in
universe" into an actively-false condition, contradicting the library's
preserve-missingness policy — and it would make :func:`where`'s NaN rule
unreachable, since a bool frame cannot hold NaN.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .registry import operator
from .utils import Matrix, align_binary, require_dataframe_operand

__all__ = [
    "greater",
    "less",
    "equal",
    "logical_and",
    "logical_or",
    "logical_not",
    "where",
]


def _as_array(value: Matrix | float, template: Matrix) -> np.ndarray:
    """Broadcast an operand to ``template``'s shape as a float array."""
    if isinstance(value, pd.DataFrame):
        return value.to_numpy(dtype="float64")
    return np.full(template.shape, float(value), dtype="float64")


def _pick_template(*operands: Matrix | float) -> Matrix:
    """Return the first DataFrame operand, used for output labels."""
    for operand in operands:
        if isinstance(operand, pd.DataFrame):
            return operand
    raise TypeError("at least one operand must be a DataFrame")


def _compare(
    x: Matrix | float,
    y: Matrix | float,
    op: str,
) -> Matrix:
    """Shared implementation of the three comparison operators."""
    require_dataframe_operand(x, y, op)
    left, right = align_binary(x, y)
    template = _pick_template(left, right)

    lv = _as_array(left, template)
    rv = _as_array(right, template)

    with np.errstate(invalid="ignore"):
        if op == "greater":
            truth = lv > rv
        elif op == "less":
            truth = lv < rv
        else:
            truth = lv == rv

    unknown = np.isnan(lv) | np.isnan(rv)
    out = np.where(unknown, np.nan, truth.astype("float64"))
    return pd.DataFrame(out, index=template.index, columns=template.columns)


@operator(
    name="greater",
    category="LOGICAL",
    arity=2,
    axis="ELEMENTWISE",
    sign_behavior="NOT_APPLICABLE",
    description="Element-wise x > y as 1.0/0.0/NaN.",
    returns_boolean=True,
)
def greater(x: Matrix | float, y: Matrix | float) -> Matrix:
    """Element-wise ``x > y``.

    Axis:
        Element-wise.

    NaN behavior:
        NaN if either operand is NaN — the comparison is *unknown*, not false.

    Alignment:
        Outer join for two DataFrames; scalars broadcast.

    Returns:
        Float DataFrame encoding ``1.0`` / ``0.0`` / ``NaN``.
    """
    return _compare(x, y, "greater")


@operator(
    name="less",
    category="LOGICAL",
    arity=2,
    axis="ELEMENTWISE",
    sign_behavior="NOT_APPLICABLE",
    description="Element-wise x < y as 1.0/0.0/NaN.",
    returns_boolean=True,
)
def less(x: Matrix | float, y: Matrix | float) -> Matrix:
    """Element-wise ``x < y``.

    Axis:
        Element-wise.

    NaN behavior:
        NaN if either operand is NaN.

    Returns:
        Float DataFrame encoding ``1.0`` / ``0.0`` / ``NaN``.
    """
    return _compare(x, y, "less")


@operator(
    name="equal",
    category="LOGICAL",
    arity=2,
    axis="ELEMENTWISE",
    sign_behavior="NOT_APPLICABLE",
    description="Element-wise x == y as 1.0/0.0/NaN.",
    returns_boolean=True,
)
def equal(x: Matrix | float, y: Matrix | float) -> Matrix:
    """Element-wise exact equality ``x == y``.

    Intended for comparison against **constants and integer-valued features**
    (spec addendum A2). Exact float equality after transforms such as
    :func:`~quantcards.operators.zscore` or ``div`` is fragile; there is
    deliberately no tolerance parameter in v1.

    Axis:
        Element-wise.

    NaN behavior:
        ``NaN == NaN`` is NaN (unknown), not ``1.0``.

    Returns:
        Float DataFrame encoding ``1.0`` / ``0.0`` / ``NaN``.
    """
    return _compare(x, y, "equal")


def _truthy(values: np.ndarray) -> np.ndarray:
    """Map values to 1.0 / 0.0, preserving NaN. Non-zero is true."""
    with np.errstate(invalid="ignore"):
        truth = (values != 0.0).astype("float64")
    return np.where(np.isnan(values), np.nan, truth)


@operator(
    name="logical_and",
    category="LOGICAL",
    arity=2,
    axis="ELEMENTWISE",
    sign_behavior="NOT_APPLICABLE",
    description="Element-wise conjunction as 1.0/0.0/NaN.",
    returns_boolean=True,
)
def logical_and(a: Matrix | float, b: Matrix | float) -> Matrix:
    """Element-wise logical AND.

    Python-safe name, since ``and`` is a keyword.

    Truthiness:
        Any non-zero, non-NaN value is true.

    NaN behavior:
        Strict (NaN-propagating): if either operand is NaN the result is NaN.
        Kleene short-circuit logic (``false AND unknown = false``) is
        deliberately not implemented in v1.

    Returns:
        Float DataFrame encoding ``1.0`` / ``0.0`` / ``NaN``.
    """
    require_dataframe_operand(a, b, "logical_and")
    left, right = align_binary(a, b)
    template = _pick_template(left, right)
    lv = _truthy(_as_array(left, template))
    rv = _truthy(_as_array(right, template))
    out = np.where(np.isnan(lv) | np.isnan(rv), np.nan, lv * rv)
    return pd.DataFrame(out, index=template.index, columns=template.columns)


@operator(
    name="logical_or",
    category="LOGICAL",
    arity=2,
    axis="ELEMENTWISE",
    sign_behavior="NOT_APPLICABLE",
    description="Element-wise disjunction as 1.0/0.0/NaN.",
    returns_boolean=True,
)
def logical_or(a: Matrix | float, b: Matrix | float) -> Matrix:
    """Element-wise logical OR.

    Python-safe name, since ``or`` is a keyword.

    NaN behavior:
        Strict, as :func:`logical_and`.

    Returns:
        Float DataFrame encoding ``1.0`` / ``0.0`` / ``NaN``.
    """
    require_dataframe_operand(a, b, "logical_or")
    left, right = align_binary(a, b)
    template = _pick_template(left, right)
    lv = _truthy(_as_array(left, template))
    rv = _truthy(_as_array(right, template))
    out = np.where(
        np.isnan(lv) | np.isnan(rv), np.nan, np.maximum(lv, rv)
    )
    return pd.DataFrame(out, index=template.index, columns=template.columns)


@operator(
    name="logical_not",
    category="LOGICAL",
    arity=1,
    axis="ELEMENTWISE",
    sign_behavior="NOT_APPLICABLE",
    description="Element-wise negation as 1.0/0.0/NaN.",
    returns_boolean=True,
)
def logical_not(a: Matrix) -> Matrix:
    """Element-wise logical NOT.

    Python-safe name, since ``not`` is a keyword.

    Formula:
        ``1.0 - truthy(a)``, with NaN preserved.

    Returns:
        Float DataFrame encoding ``1.0`` / ``0.0`` / ``NaN``.
    """
    if not isinstance(a, pd.DataFrame):
        raise TypeError("logical_not: operand must be a DataFrame")
    truth = _truthy(a.to_numpy(dtype="float64"))
    return pd.DataFrame(1.0 - truth, index=a.index, columns=a.columns)


@operator(
    name="where",
    category="LOGICAL",
    arity=3,
    axis="ELEMENTWISE",
    sign_behavior="INPUT_DEPENDENT",
    description="Ternary select: condition ? x : y.",
)
def where(
    condition: Matrix,
    x: Matrix | float,
    y: Matrix | float,
) -> Matrix:
    """Ternary selection — ``condition ? x : y``.

    Consumes the three-valued encoding produced by the comparison operators::

        condition == 1.0 (or any non-zero)  ->  x
        condition == 0.0                    ->  y
        condition is NaN                    ->  NaN

    The NaN branch requires explicit masking; ``np.where`` alone would treat NaN
    as truthy and silently select ``x``.

    Alignment:
        All three arguments are mutually aligned with an outer join
        (spec addendum A8); ``x`` and ``y`` may be scalars.

    Args:
        condition: Truth matrix.
        x: Value chosen where the condition is true.
        y: Value chosen where the condition is false.

    Returns:
        DataFrame carrying the union of the DataFrame arguments' labels.

    Raises:
        TypeError: If ``condition`` is not a DataFrame.
    """
    if not isinstance(condition, pd.DataFrame):
        raise TypeError("where: condition must be a DataFrame")

    template = condition
    for operand in (x, y):
        if isinstance(operand, pd.DataFrame):
            template, _ = template.align(operand, join="outer")

    cond = condition.reindex(index=template.index, columns=template.columns)
    cv = _truthy(cond.to_numpy(dtype="float64"))

    def resolve(value: Matrix | float) -> np.ndarray:
        if isinstance(value, pd.DataFrame):
            return value.reindex(
                index=template.index, columns=template.columns
            ).to_numpy(dtype="float64")
        return np.full(template.shape, float(value), dtype="float64")

    xv, yv = resolve(x), resolve(y)
    chosen = np.where(cv == 1.0, xv, yv)
    out = np.where(np.isnan(cv), np.nan, chosen)
    return pd.DataFrame(out, index=template.index, columns=template.columns)
