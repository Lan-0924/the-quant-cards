"""Validation and numerical-safety utility tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards.operators.utils import (
    EPSILON,
    rolling_blocks,
    safe_div,
    sanitize_numeric,
    validate_clip_bounds,
    validate_matrix,
    validate_min_periods,
    validate_quantiles,
    validate_window,
)


# -- validate_window ----------------------------------------------------

@pytest.mark.parametrize("value", [1, 2, 100, np.int64(5)])
def test_validate_window_accepts_positive_ints(value):
    assert validate_window(value) == int(value)


@pytest.mark.parametrize("value", [0, -1, -100])
def test_validate_window_rejects_non_positive(value):
    with pytest.raises(ValueError):
        validate_window(value)


@pytest.mark.parametrize("value", [1.5, "20", None, True, [1]])
def test_validate_window_rejects_wrong_type(value):
    with pytest.raises(TypeError):
        validate_window(value)


# -- validate_min_periods ----------------------------------------------

def test_min_periods_defaults_to_window():
    assert validate_min_periods(10) == 10


@pytest.mark.parametrize("value", [1, 5, 10])
def test_min_periods_accepts_in_range(value):
    assert validate_min_periods(10, value) == value


@pytest.mark.parametrize("value", [0, 11, -1])
def test_min_periods_rejects_out_of_range(value):
    with pytest.raises(ValueError):
        validate_min_periods(10, value)


def test_min_periods_rejects_wrong_type():
    with pytest.raises(TypeError):
        validate_min_periods(10, 2.5)


# -- quantiles / clip bounds -------------------------------------------

def test_validate_quantiles_ok():
    assert validate_quantiles(0.1, 0.9) == (0.1, 0.9)


@pytest.mark.parametrize("lo,hi", [(0.9, 0.1), (0.5, 0.5), (-0.1, 0.5), (0.1, 1.1)])
def test_validate_quantiles_rejects_invalid(lo, hi):
    with pytest.raises(ValueError):
        validate_quantiles(lo, hi)


def test_validate_clip_bounds_ok():
    assert validate_clip_bounds(-1.0, 1.0) == (-1.0, 1.0)
    assert validate_clip_bounds(2.0, 2.0) == (2.0, 2.0)


def test_validate_clip_bounds_rejects_inverted():
    with pytest.raises(ValueError):
        validate_clip_bounds(1.0, -1.0)


# -- validate_matrix (addendum A7) -------------------------------------

def test_validate_matrix_accepts_canonical_frame():
    index = pd.date_range("2025-01-01", periods=3, freq="h", tz="UTC")
    frame = pd.DataFrame({"A": [1.0, 2.0, 3.0]}, index=index)
    assert validate_matrix(frame) is frame


def test_validate_matrix_rejects_non_dataframe():
    with pytest.raises(TypeError):
        validate_matrix([1, 2, 3])


def test_validate_matrix_rejects_unsorted_index():
    index = pd.to_datetime(["2025-01-02", "2025-01-01"], utc=True)
    frame = pd.DataFrame({"A": [1.0, 2.0]}, index=index)
    with pytest.raises(ValueError, match="monotonically increasing"):
        validate_matrix(frame)


def test_validate_matrix_rejects_duplicate_index():
    index = pd.to_datetime(["2025-01-01", "2025-01-01"], utc=True)
    frame = pd.DataFrame({"A": [1.0, 2.0]}, index=index)
    with pytest.raises(ValueError, match="unique"):
        validate_matrix(frame)


def test_validate_matrix_rejects_duplicate_columns():
    index = pd.date_range("2025-01-01", periods=2, freq="h", tz="UTC")
    frame = pd.DataFrame([[1.0, 2.0], [3.0, 4.0]], index=index, columns=["A", "A"])
    with pytest.raises(ValueError, match="columns must be unique"):
        validate_matrix(frame)


# -- sanitize_numeric --------------------------------------------------

def test_sanitize_converts_infinity_to_nan():
    frame = pd.DataFrame({"A": [1.0, np.inf, -np.inf, np.nan]})
    out = sanitize_numeric(frame)
    assert out["A"].iloc[0] == 1.0
    assert out["A"].iloc[1:].isna().all()


def test_sanitize_preserves_labels():
    index = pd.date_range("2025-01-01", periods=2, freq="h", tz="UTC")
    frame = pd.DataFrame({"X": [1.0, 2.0]}, index=index)
    out = sanitize_numeric(frame)
    pd.testing.assert_index_equal(out.index, frame.index)
    pd.testing.assert_index_equal(out.columns, frame.columns)


def test_sanitize_does_not_mutate_input():
    frame = pd.DataFrame({"A": [np.inf]})
    snapshot = frame.copy()
    sanitize_numeric(frame)
    pd.testing.assert_frame_equal(frame, snapshot)


# -- safe_div ----------------------------------------------------------

def test_safe_div_normal():
    x = pd.DataFrame({"A": [10.0]})
    y = pd.DataFrame({"A": [4.0]})
    assert safe_div(x, y)["A"].iloc[0] == 2.5


def test_safe_div_zero_denominator_is_nan():
    x = pd.DataFrame({"A": [1.0]})
    y = pd.DataFrame({"A": [0.0]})
    assert np.isnan(safe_div(x, y)["A"].iloc[0])


def test_safe_div_epsilon_denominator_is_nan():
    x = pd.DataFrame({"A": [1.0]})
    y = pd.DataFrame({"A": [EPSILON / 2]})
    assert np.isnan(safe_div(x, y)["A"].iloc[0])


def test_safe_div_scalar_denominator():
    x = pd.DataFrame({"A": [1.0, 2.0]})
    assert safe_div(x, 2.0)["A"].tolist() == [0.5, 1.0]


def test_safe_div_scalar_zero_denominator():
    x = pd.DataFrame({"A": [1.0]})
    assert np.isnan(safe_div(x, 0.0)["A"].iloc[0])


def test_safe_div_never_returns_infinity():
    x = pd.DataFrame({"A": [1e300]})
    y = pd.DataFrame({"A": [1e-300]})
    out = safe_div(x, y)
    assert not np.isinf(out.to_numpy()).any()


def test_safe_div_rejects_negative_epsilon():
    x = pd.DataFrame({"A": [1.0]})
    with pytest.raises(ValueError):
        safe_div(x, 1.0, epsilon=-1.0)


def test_safe_div_requires_a_dataframe():
    with pytest.raises(TypeError):
        safe_div(1.0, 2.0)


# -- rolling_blocks ----------------------------------------------------

@pytest.mark.parametrize("n_rows", [1, 2, 3, 5, 10, 37, 100])
@pytest.mark.parametrize("window", [1, 2, 3, 5, 7])
@pytest.mark.parametrize("chunk", [1, 2, 3, 7, 50])
def test_rolling_blocks_cover_exactly_the_valid_rows(n_rows, window, chunk):
    """Blocks must write every row that has a complete window, exactly once."""
    written: list[int] = []
    for read_start, read_stop, dst_start, src_start in rolling_blocks(
        n_rows, window, chunk
    ):
        n_windows = read_stop - read_start - window + 1
        assert n_windows > 0
        assert 0 <= src_start < n_windows
        assert read_stop - dst_start == n_windows - src_start
        written.extend(range(dst_start, read_stop))

    expected = list(range(window - 1, n_rows)) if n_rows >= window else []
    assert written == expected


def test_rolling_blocks_empty_when_history_too_short():
    assert list(rolling_blocks(3, 5)) == []
    assert list(rolling_blocks(0, 1)) == []
