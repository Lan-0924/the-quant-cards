"""Registry, spec-metadata and public-API tests."""

from __future__ import annotations

import pandas as pd
import pytest

from quantcards import operators as ops
from quantcards.operators.registry import (
    OperatorSpec,
    get_operator,
    get_operators,
    has_operator,
    list_operator_names,
    register_operator,
    registry_size,
)
from quantcards.operators.specs import AXES, CATEGORIES, SIGN_BEHAVIORS

#: The exact inventory required by spec section 31.
EXPECTED = {
    "MATHEMATICAL": {
        "neg", "abs", "sign", "sqrt", "signed_sqrt", "log", "signed_log1p",
        "exp", "square", "power", "clip", "add", "sub", "mul", "div",
    },
    "CROSS_SECTIONAL": {
        "rank", "signed_rank", "zscore", "demean", "scale_l1", "scale_l2",
        "scale_maxabs", "winsorize",
    },
    "TIME_SERIES": {
        "ts_mean", "ts_sum", "ts_std", "ts_var", "ts_min", "ts_max",
        "ts_median", "ts_rank", "ts_delta", "ts_return", "ts_log_return",
        "ts_zscore", "ts_argmax", "ts_argmin", "ts_decay_linear", "ts_backfill",
    },
    "STATISTICAL": {
        "ts_corr", "ts_cov", "ts_beta", "ts_regression_residual", "ts_skew",
        "ts_kurtosis",
    },
    "LOGICAL": {
        "greater", "less", "equal", "logical_and", "logical_or", "logical_not",
        "where",
    },
}


def test_full_inventory_registered():
    for category, names in EXPECTED.items():
        registered = set(list_operator_names(category))
        assert registered == names, (
            f"{category}: missing={names - registered}, "
            f"unexpected={registered - names}"
        )


def test_total_operator_count():
    assert registry_size() == sum(len(v) for v in EXPECTED.values())


def test_no_group_operators():
    """Group operators are explicitly deferred (spec section 3.1)."""
    forbidden = {
        "group_mean", "group_demean", "group_rank", "group_zscore",
        "group_neutralize",
    }
    assert forbidden.isdisjoint(set(list_operator_names()))


def test_duplicate_registration_rejected():
    spec = get_operator("ts_mean")
    with pytest.raises(ValueError, match="already registered"):
        register_operator(spec)


def test_get_operator_unknown_raises():
    with pytest.raises(KeyError):
        get_operator("does_not_exist")


def test_has_operator():
    assert has_operator("rank")
    assert not has_operator("nope")


def test_get_operators_invalid_category():
    with pytest.raises(ValueError):
        get_operators("NOT_A_CATEGORY")


def test_registry_is_deterministic():
    assert list_operator_names() == list_operator_names()


def test_all_specs_have_valid_metadata():
    for spec in get_operators():
        assert spec.category in CATEGORIES
        assert spec.axis in AXES
        assert spec.sign_behavior in SIGN_BEHAVIORS
        assert spec.arity >= 1
        assert callable(spec.function)
        assert spec.description, f"{spec.name} has no description"


def test_windowed_operators_declare_window_param():
    for spec in get_operators():
        if spec.requires_window:
            assert "window" in spec.param_names


def test_spec_rejects_bad_category():
    with pytest.raises(ValueError):
        OperatorSpec(
            name="x", category="BOGUS", function=lambda a: a, arity=1,
            axis="ELEMENTWISE",
        )


def test_spec_rejects_bad_axis():
    with pytest.raises(ValueError):
        OperatorSpec(
            name="x", category="MATHEMATICAL", function=lambda a: a, arity=1,
            axis="BOGUS",
        )


def test_spec_rejects_zero_arity():
    with pytest.raises(ValueError):
        OperatorSpec(
            name="x", category="MATHEMATICAL", function=lambda: None, arity=0,
            axis="ELEMENTWISE",
        )


def test_spec_rejects_non_callable():
    with pytest.raises(TypeError):
        OperatorSpec(
            name="x", category="MATHEMATICAL", function="nope", arity=1,
            axis="ELEMENTWISE",
        )


def test_spec_requires_window_in_params():
    with pytest.raises(ValueError):
        OperatorSpec(
            name="x", category="TIME_SERIES", function=lambda a: a, arity=1,
            axis="TIME_SERIES", requires_window=True, param_names=(),
        )


def test_spec_is_json_serializable():
    payload = get_operator("ts_mean").to_dict()
    assert payload["name"] == "ts_mean"
    assert payload["requires_window"] is True
    assert "function" not in payload


def test_registry_function_is_callable_end_to_end():
    index = pd.date_range("2025-01-01", periods=4, freq="h", tz="UTC")
    data = pd.DataFrame({"A": [1.0, 2.0, 3.0, 4.0]}, index=index)

    spec = get_operator("ts_mean")
    out = spec.function(data, window=2)

    assert out["A"].iloc[1] == pytest.approx(1.5)


def test_public_import_style_works():
    """The exact import from spec section 19 must work."""
    from quantcards.operators import (  # noqa: F401
        rank,
        signed_log1p,
        ts_corr,
        ts_mean,
        ts_rank,
    )


def test_all_exports_exist():
    for name in ops.__all__:
        assert hasattr(ops, name), f"{name} in __all__ but not exported"


def test_sign_behavior_assignments():
    """Spot-check the documented sign semantics."""
    assert get_operator("neg").sign_behavior == "INVERT"
    assert get_operator("abs").sign_behavior == "DESTROY"
    assert get_operator("square").sign_behavior == "DESTROY"
    assert get_operator("sign").sign_behavior == "PRESERVE"
    assert get_operator("signed_sqrt").sign_behavior == "PRESERVE"
    assert get_operator("signed_log1p").sign_behavior == "PRESERVE"
    assert get_operator("signed_rank").sign_behavior == "PRESERVE"
    assert get_operator("rank").sign_behavior == "NOT_APPLICABLE"
    assert get_operator("ts_corr").sign_behavior == "NOT_APPLICABLE"
    assert get_operator("ts_argmax").sign_behavior == "NOT_APPLICABLE"
    assert get_operator("add").sign_behavior == "INPUT_DEPENDENT"


def test_boolean_returning_operators_flagged():
    for name in ("greater", "less", "equal", "logical_and", "logical_or",
                 "logical_not"):
        assert get_operator(name).returns_boolean, name
