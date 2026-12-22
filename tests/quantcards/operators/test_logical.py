"""Logical / conditional operator tests.

These assert the three-valued float encoding from spec addendum A1, which is the
whole point of not returning pandas' bool dtype.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards import operators as ops

COMPARISONS = [ops.greater, ops.less, ops.equal]


def frame(values: list[float]) -> pd.DataFrame:
    index = pd.date_range("2025-01-01", periods=len(values), freq="h", tz="UTC")
    return pd.DataFrame({"A": values}, index=index)


def col(out: pd.DataFrame) -> list[float]:
    return out["A"].tolist()


# -- encoding -----------------------------------------------------------

@pytest.mark.parametrize("func", COMPARISONS + [ops.logical_and, ops.logical_or])
def test_output_is_float_not_bool(func):
    a, b = frame([1.0, 2.0]), frame([2.0, 1.0])
    out = func(a, b)
    assert out.dtypes.iloc[0] == np.dtype("float64")


def test_logical_not_is_float():
    assert ops.logical_not(frame([1.0])).dtypes.iloc[0] == np.dtype("float64")


def test_greater_values():
    out = col(ops.greater(frame([1.0, 3.0]), frame([2.0, 2.0])))
    assert out == [0.0, 1.0]


def test_less_values():
    out = col(ops.less(frame([1.0, 3.0]), frame([2.0, 2.0])))
    assert out == [1.0, 0.0]


def test_equal_values():
    out = col(ops.equal(frame([1.0, 2.0]), frame([2.0, 2.0])))
    assert out == [0.0, 1.0]


# -- NaN semantics (the reason for the float encoding) ------------------

@pytest.mark.parametrize("func", COMPARISONS)
def test_nan_operand_yields_nan_not_false(func):
    out = col(func(frame([np.nan]), frame([1.0])))
    assert np.isnan(out[0])


@pytest.mark.parametrize("func", COMPARISONS)
def test_nan_against_scalar_yields_nan(func):
    out = col(func(frame([np.nan]), 1.0))
    assert np.isnan(out[0])


def test_nan_equals_nan_is_unknown():
    out = col(ops.equal(frame([np.nan]), frame([np.nan])))
    assert np.isnan(out[0])


def test_logical_and_strict_nan():
    out = col(ops.logical_and(frame([0.0]), frame([np.nan])))
    assert np.isnan(out[0])  # strict, not Kleene (which would give 0.0)


def test_logical_or_strict_nan():
    out = col(ops.logical_or(frame([1.0]), frame([np.nan])))
    assert np.isnan(out[0])


def test_logical_not_preserves_nan():
    out = col(ops.logical_not(frame([np.nan])))
    assert np.isnan(out[0])


# -- truth tables -------------------------------------------------------

def test_logical_and_table():
    a = frame([0.0, 0.0, 1.0, 1.0])
    b = frame([0.0, 1.0, 0.0, 1.0])
    assert col(ops.logical_and(a, b)) == [0.0, 0.0, 0.0, 1.0]


def test_logical_or_table():
    a = frame([0.0, 0.0, 1.0, 1.0])
    b = frame([0.0, 1.0, 0.0, 1.0])
    assert col(ops.logical_or(a, b)) == [0.0, 1.0, 1.0, 1.0]


def test_logical_not_table():
    assert col(ops.logical_not(frame([0.0, 1.0]))) == [1.0, 0.0]


def test_nonzero_is_truthy():
    assert col(ops.logical_not(frame([5.0, -3.0, 0.0]))) == [0.0, 0.0, 1.0]


def test_logical_and_with_nonzero_values():
    out = col(ops.logical_and(frame([7.0]), frame([-2.0])))
    assert out == [1.0]


# -- where --------------------------------------------------------------

def test_where_selects_branches():
    condition = frame([1.0, 0.0])
    out = col(ops.where(condition, 10.0, -10.0))
    assert out == [10.0, -10.0]


def test_where_nan_condition_is_nan():
    """The critical case: np.where alone would treat NaN as truthy."""
    out = col(ops.where(frame([np.nan]), 10.0, -10.0))
    assert np.isnan(out[0])


def test_where_with_dataframe_branches():
    condition = frame([1.0, 0.0])
    x, y = frame([1.0, 2.0]), frame([100.0, 200.0])
    assert col(ops.where(condition, x, y)) == [1.0, 200.0]


def test_where_composes_with_comparison():
    """End-to-end: the encoding produced by greater() must feed where()."""
    data = frame([1.0, np.nan, 3.0])
    condition = ops.greater(data, 2.0)
    out = col(ops.where(condition, data, ops.neg(data)))
    assert out[0] == -1.0
    assert np.isnan(out[1])
    assert out[2] == 3.0


def test_where_rejects_non_dataframe_condition():
    with pytest.raises(TypeError):
        ops.where(1.0, frame([1.0]), frame([2.0]))


def test_where_alignment_union():
    index = pd.date_range("2025-01-01", periods=2, freq="h", tz="UTC")
    condition = pd.DataFrame({"A": [1.0, 1.0]}, index=index)
    x = pd.DataFrame({"A": [1.0, 1.0], "B": [2.0, 2.0]}, index=index)
    out = ops.where(condition, x, 0.0)
    assert list(out.columns) == ["A", "B"]
    assert np.isnan(out["B"]).all()  # condition unknown for B


# -- scalars and alignment ---------------------------------------------

@pytest.mark.parametrize("func", COMPARISONS)
def test_scalar_broadcast_both_sides(func):
    data = frame([1.0, 2.0, 3.0])
    assert len(col(func(data, 2.0))) == 3
    assert len(col(func(2.0, data))) == 3


@pytest.mark.parametrize("func", COMPARISONS + [ops.logical_and, ops.logical_or])
def test_requires_a_dataframe(func):
    with pytest.raises(TypeError):
        func(1.0, 2.0)


@pytest.mark.parametrize("func", COMPARISONS)
def test_labels_preserved(func, panel):
    out = func(panel, 0.0)
    pd.testing.assert_index_equal(out.index, panel.index)
    pd.testing.assert_index_equal(out.columns, panel.columns)


@pytest.mark.parametrize("func", COMPARISONS)
def test_input_not_mutated(func, panel):
    snapshot = panel.copy()
    func(panel, 0.0)
    pd.testing.assert_frame_equal(panel, snapshot)
