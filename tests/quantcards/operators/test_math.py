"""Mathematical operator tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards import operators as ops


def frame(values: list[float]) -> pd.DataFrame:
    index = pd.date_range("2025-01-01", periods=len(values), freq="h", tz="UTC")
    return pd.DataFrame({"A": values}, index=index)


def col(out: pd.DataFrame) -> list[float]:
    return out["A"].tolist()


# -- unary -------------------------------------------------------------

def test_neg():
    assert col(ops.neg(frame([1.0, -2.0, 0.0]))) == [-1.0, 2.0, 0.0]


def test_absolute():
    assert col(ops.absolute(frame([1.0, -2.0, 0.0]))) == [1.0, 2.0, 0.0]


def test_abs_not_exported_as_builtin_shadow():
    """Registry name is 'abs' but the Python export is 'absolute'."""
    assert ops.has_operator("abs")
    assert not hasattr(ops, "abs") or ops.absolute is not None
    assert "abs" not in ops.__all__
    assert "absolute" in ops.__all__


def test_sign():
    out = col(ops.sign(frame([-5.0, 0.0, 3.0, np.nan])))
    assert out[:3] == [-1.0, 0.0, 1.0]
    assert np.isnan(out[3])


def test_sqrt_negative_is_nan():
    out = col(ops.sqrt(frame([4.0, -1.0, 0.0])))
    assert out[0] == 2.0
    assert np.isnan(out[1])
    assert out[2] == 0.0


def test_signed_sqrt_examples():
    out = col(ops.signed_sqrt(frame([-4.0, 0.0, 9.0])))
    assert out == pytest.approx([-2.0, 0.0, 3.0])


def test_log_non_positive_is_nan():
    out = col(ops.log(frame([np.e, 0.0, -1.0])))
    assert out[0] == pytest.approx(1.0)
    assert np.isnan(out[1])
    assert np.isnan(out[2])


def test_signed_log1p_preserves_sign():
    out = col(ops.signed_log1p(frame([-1.0, 0.0, 1.0])))
    assert out[0] == pytest.approx(-np.log(2.0))
    assert out[1] == 0.0
    assert out[2] == pytest.approx(np.log(2.0))


def test_exp_overflow_is_nan():
    out = col(ops.exp(frame([0.0, 1e6])))
    assert out[0] == 1.0
    assert np.isnan(out[1])


def test_square():
    assert col(ops.square(frame([-3.0, 2.0]))) == [9.0, 4.0]


def test_power_integer_exponent():
    assert col(ops.power(frame([2.0, -2.0]), 3)) == [8.0, -8.0]


def test_power_fractional_exponent_of_negative_is_nan():
    out = col(ops.power(frame([4.0, -4.0]), 0.5))
    assert out[0] == 2.0
    assert np.isnan(out[1])


def test_power_rejects_non_numeric():
    with pytest.raises(TypeError):
        ops.power(frame([1.0]), "2")


def test_clip():
    assert col(ops.clip(frame([-5.0, 0.5, 5.0]), -1.0, 1.0)) == [-1.0, 0.5, 1.0]


def test_clip_rejects_inverted_bounds():
    with pytest.raises(ValueError):
        ops.clip(frame([1.0]), 1.0, -1.0)


@pytest.mark.parametrize(
    "func",
    [ops.neg, ops.absolute, ops.sign, ops.sqrt, ops.signed_sqrt, ops.log,
     ops.signed_log1p, ops.exp, ops.square],
)
def test_nan_preserved(func):
    assert np.isnan(col(func(frame([np.nan])))[0])


# -- binary ------------------------------------------------------------

def test_add_frames():
    a, b = frame([1.0, 2.0]), frame([10.0, 20.0])
    assert col(ops.add(a, b)) == [11.0, 22.0]


def test_add_scalar_both_directions():
    a = frame([1.0, 2.0])
    assert col(ops.add(a, 10.0)) == [11.0, 12.0]
    assert col(ops.add(10.0, a)) == [11.0, 12.0]


def test_sub_and_mul():
    a, b = frame([5.0]), frame([2.0])
    assert col(ops.sub(a, b)) == [3.0]
    assert col(ops.mul(a, b)) == [10.0]


def test_div_guards_zero():
    out = col(ops.div(frame([1.0, 1.0]), frame([2.0, 0.0])))
    assert out[0] == 0.5
    assert np.isnan(out[1])


def test_div_guards_epsilon_denominator():
    out = col(ops.div(frame([1.0]), frame([1e-15])))
    assert np.isnan(out[0])


def test_binary_requires_a_dataframe():
    with pytest.raises(TypeError):
        ops.add(1.0, 2.0)


def test_alignment_produces_union_with_nan():
    index = pd.date_range("2025-01-01", periods=2, freq="h", tz="UTC")
    a = pd.DataFrame({"A": [1.0, 2.0], "B": [1.0, 1.0]}, index=index)
    b = pd.DataFrame({"B": [1.0, 1.0], "C": [5.0, 5.0]}, index=index)

    out = ops.add(a, b)

    assert list(out.columns) == ["A", "B", "C"]
    assert out["A"].isna().all()
    assert out["C"].isna().all()
    assert out["B"].tolist() == [2.0, 2.0]


def test_nan_overlap_propagates():
    a, b = frame([1.0, np.nan]), frame([np.nan, 2.0])
    out = col(ops.add(a, b))
    assert np.isnan(out[0]) and np.isnan(out[1])


def test_no_infinity_in_outputs():
    """Multiplication overflow must be sanitised, never returned as Inf."""
    big = frame([1e308, 1e308])
    out = ops.mul(big, big)
    assert not np.isinf(out.to_numpy()).any()


def test_input_not_mutated():
    data = frame([1.0, -2.0])
    snapshot = data.copy()
    ops.neg(data)
    ops.absolute(data)
    ops.add(data, 5.0)
    pd.testing.assert_frame_equal(data, snapshot)
