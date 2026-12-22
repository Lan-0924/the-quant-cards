"""QuantCard Operator Library.

A composable, numerically safe set of operators for transforming feature
matrices into alpha signals.

Canonical data contract::

    index   = timestamp (unique, monotonically increasing)
    columns = symbol
    values  = float64

Import operators directly, or discover them through the registry::

    from quantcards.operators import rank, ts_mean, signed_log1p
    from quantcards.operators.registry import get_operator

    spec = get_operator("ts_mean")
    result = spec.function(matrix, window=20)

Note ``abs`` is exported as :func:`absolute` to avoid shadowing the builtin; its
registry name is still ``"abs"``.
"""

from __future__ import annotations

from .cross_sectional import (
    demean,
    rank,
    scale_l1,
    scale_l2,
    scale_maxabs,
    signed_rank,
    winsorize,
    zscore,
)
from .logical import (
    equal,
    greater,
    less,
    logical_and,
    logical_not,
    logical_or,
    where,
)
from .math import (
    absolute,
    add,
    clip,
    div,
    exp,
    log,
    mul,
    neg,
    power,
    sign,
    signed_log1p,
    signed_sqrt,
    sqrt,
    square,
    sub,
)
from .registry import (
    get_operator,
    get_operators,
    has_operator,
    list_operator_names,
    registry_size,
)
from .specs import AXES, CATEGORIES, SIGN_BEHAVIORS, OperatorSpec
from .statistical import (
    ts_beta,
    ts_corr,
    ts_cov,
    ts_kurtosis,
    ts_regression_residual,
    ts_skew,
)
from .time_series import (
    ts_argmax,
    ts_argmin,
    ts_backfill,
    ts_decay_linear,
    ts_delta,
    ts_log_return,
    ts_max,
    ts_mean,
    ts_median,
    ts_min,
    ts_rank,
    ts_return,
    ts_std,
    ts_sum,
    ts_var,
    ts_zscore,
)
from .utils import EPSILON, safe_div, sanitize_numeric, validate_matrix

__all__ = [
    # mathematical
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
    # cross-sectional
    "rank",
    "signed_rank",
    "zscore",
    "demean",
    "scale_l1",
    "scale_l2",
    "scale_maxabs",
    "winsorize",
    # time-series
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
    # statistical
    "ts_corr",
    "ts_cov",
    "ts_beta",
    "ts_regression_residual",
    "ts_skew",
    "ts_kurtosis",
    # logical
    "greater",
    "less",
    "equal",
    "logical_and",
    "logical_or",
    "logical_not",
    "where",
    # registry / metadata
    "OperatorSpec",
    "get_operator",
    "get_operators",
    "has_operator",
    "list_operator_names",
    "registry_size",
    "CATEGORIES",
    "AXES",
    "SIGN_BEHAVIORS",
    # numerical utilities
    "EPSILON",
    "safe_div",
    "sanitize_numeric",
    "validate_matrix",
]
