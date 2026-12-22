"""Expression-tree evaluation.

Evaluates ASTs bottom-up into alpha value panels, with two optimisations that
matter at search scale:

1. **Common-subexpression caching.** Thousands of candidates share subtrees; each
   distinct subtree is computed once per executor instance. The cache key is the
   canonical string, which is exactly the alpha identity, so cache hits are
   guaranteed semantically correct.
2. **Labels validated once.** The canonical contract is asserted when features
   enter the executor, not inside each operator (spec addendum A7), so the
   ~50-200 µs pandas per-call overhead is not paid per node.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..operators.registry import get_operator
from ..operators.utils import validate_matrix
from .ast_nodes import ConstantNode, FeatureNode, Node, OperatorNode

logger = logging.getLogger(__name__)


class ExecutionError(RuntimeError):
    """Raised when an expression cannot be evaluated."""


@dataclass(slots=True)
class HealthReport:
    """Numerical-health verdict for an evaluated alpha.

    Attributes:
        healthy: Whether the panel is usable.
        reason: Failure reason, empty when healthy.
        nan_ratio: Fraction of NaN cells after the warm-up period.
        distinct_ratio: Fraction of rows whose cross-section is not constant.
    """

    healthy: bool
    reason: str = ""
    nan_ratio: float = float("nan")
    distinct_ratio: float = float("nan")


class Executor:
    """Evaluates expression trees against a set of feature matrices.

    Args:
        features: Mapping of ``"<feature>:<aggregation>"`` (or bare feature name)
            to wide matrices. Every matrix must satisfy the canonical contract.
        validate: Validate the input matrices on construction. Leave on unless
            the caller has already validated them.
        cache_size: Maximum number of cached subexpression panels. The cache is
            cleared wholesale when exceeded, which is adequate for the
            batch-per-generation access pattern.
    """

    def __init__(
        self,
        features: dict[str, pd.DataFrame],
        *,
        validate: bool = True,
        cache_size: int = 32,
    ) -> None:
        if not features:
            raise ValueError("at least one feature matrix is required")
        if validate:
            for key, matrix in features.items():
                validate_matrix(matrix, name=f"feature[{key}]")

        self._features: dict[str, pd.DataFrame] = {}
        for key, matrix in features.items():
            self._features[key] = matrix
            if ":" not in key:
                # Bare feature names represent the default ("last") aggregation.
                # Explicitly register as "<key>:last" so canonical lookup succeeds,
                # while requests for other aggregations (e.g. "<key>:mean") will fail explicitly.
                self._features[f"{key}:last"] = matrix

        self._cache: dict[str, pd.DataFrame] = {}
        self._cache_size = cache_size
        self.hits = 0
        self.misses = 0

        first = next(iter(features.values()))
        self.index = first.index
        self.columns = first.columns

    # -- feature access -------------------------------------------------

    def _resolve_feature(self, node: FeatureNode) -> pd.DataFrame:
        key = node.to_string()  # canonical "name:aggregation" form
        if key in self._features:
            return self._features[key]
        raise ExecutionError(
            f"feature {key!r} not loaded; "
            f"available: {sorted(self._features)[:10]}"
        )


    # -- evaluation -----------------------------------------------------

    def evaluate(self, node: Node) -> pd.DataFrame:
        """Evaluate ``node`` into a value panel.

        Args:
            node: Root of the expression tree.

        Returns:
            Wide DataFrame of alpha values.

        Raises:
            ExecutionError: If a feature is missing or an operator fails.
        """
        key = node.to_string()
        cached = self._cache.get(key)
        if cached is not None:
            self.hits += 1
            return cached

        self.misses += 1
        result = self._evaluate_uncached(node)

        if len(self._cache) >= self._cache_size:
            self._cache.clear()
        self._cache[key] = result
        return result

    def _evaluate_uncached(self, node: Node) -> pd.DataFrame:
        if isinstance(node, FeatureNode):
            return self._resolve_feature(node)

        if isinstance(node, ConstantNode):
            return pd.DataFrame(
                float(node.value), index=self.index, columns=self.columns
            )

        if isinstance(node, OperatorNode):
            spec = get_operator(node.op)
            operands = [self.evaluate(child) for child in node.operands]
            params = node.param_dict()
            try:
                with np.errstate(all="ignore"):
                    return spec.function(*operands, **params)
            except (ValueError, TypeError) as exc:
                raise ExecutionError(f"{node.to_string()}: {exc}") from exc

        raise ExecutionError(f"unsupported node type: {type(node).__name__}")

    def clear_cache(self) -> None:
        """Drop all cached subexpressions."""
        self._cache.clear()

    @property
    def cache_stats(self) -> dict[str, int]:
        """Cache hit/miss counters and current size."""
        return {"hits": self.hits, "misses": self.misses, "size": len(self._cache)}


def check_health(
    panel: pd.DataFrame,
    *,
    warmup: int = 0,
    max_nan_ratio: float = 0.5,
    min_distinct_ratio: float = 0.5,
    reference: pd.DataFrame | None = None,
) -> HealthReport:
    """Numerical-health gate applied before an alpha is stored.

    Rejects the degenerate outputs a random search produces in bulk: all-NaN
    panels, constant panels (no cross-sectional information, so IC is undefined),
    and panels that lose most of the data they were given.

    Args:
        panel: Evaluated alpha values.
        warmup: Leading rows to ignore, normally the tree's lookback.
        max_nan_ratio: Maximum tolerated NaN fraction, measured **relative to
            ``reference``** when one is supplied.
        min_distinct_ratio: Minimum fraction of informative rows — rows whose
            valid cross-section is not constant.
        reference: Panel defining which cells could legitimately hold a value,
            normally the universe-masked source feature. Under a dynamic
            universe most cells are structurally NaN (a Top50 universe spanning
            three years has ~155 distinct symbols but only ~55 active at once),
            so an absolute NaN ratio would reject every alpha regardless of
            quality. With a reference, the ratio measures how much data the
            expression *destroyed*, which is the property actually of interest.

    Returns:
        :class:`HealthReport`.
    """
    body = panel.iloc[warmup:] if warmup else panel
    if body.empty:
        return HealthReport(False, "empty_after_warmup")

    values = body.to_numpy(dtype="float64")
    if values.size == 0:
        return HealthReport(False, "empty_panel")

    valid = ~np.isnan(values)
    n_valid = int(np.count_nonzero(valid))

    if n_valid == 0:
        return HealthReport(False, "all_nan", 1.0, 0.0)

    if reference is not None:
        expected = reference.reindex(
            index=body.index, columns=body.columns
        ).notna().to_numpy()
        n_expected = int(np.count_nonzero(expected))
        # Fraction of cells that *should* have had a value but do not.
        nan_ratio = (
            1.0 - n_valid / n_expected if n_expected > 0 else 1.0
        )
    else:
        nan_ratio = 1.0 - n_valid / values.size

    nan_ratio = float(min(max(nan_ratio, 0.0), 1.0))
    if nan_ratio > max_nan_ratio:
        return HealthReport(False, "too_many_nan", nan_ratio, float("nan"))

    if np.any(np.isinf(values)):
        return HealthReport(False, "infinite_values", nan_ratio, float("nan"))

    # A row is informative if its valid values are not all identical. Rows that
    # are entirely NaN are excluded explicitly rather than fed to np.nanmin,
    # which would emit "All-NaN slice encountered".
    finite = np.isfinite(values)
    has_any = finite.any(axis=1)
    spread = np.zeros(values.shape[0], dtype="float64")
    if has_any.any():
        subset = values[has_any]
        spread[has_any] = np.nanmax(subset, axis=1) - np.nanmin(subset, axis=1)
    informative = has_any & (spread > 1e-12)
    distinct_ratio = float(np.count_nonzero(informative) / len(spread))

    if distinct_ratio < min_distinct_ratio:
        return HealthReport(False, "constant_cross_section", nan_ratio, distinct_ratio)

    return HealthReport(True, "", nan_ratio, distinct_ratio)


def validate_no_lookahead(node: Node, n_rows: int) -> None:
    """Static check that a tree can be evaluated without future data.

    Operators declare their temporal footprint through ``window`` parameters, and
    :attr:`Node.lookback` composes them additively. The only failure mode this
    can catch statically is a tree whose required history exceeds the sample —
    every operator in the library is right-aligned by construction, so no node
    can reference ``t + k``.

    Args:
        node: Expression tree.
        n_rows: Rows available in the evaluation window.

    Raises:
        ValueError: If the tree needs more history than exists, or a window is
            non-positive.
    """
    for current in node.walk():
        if isinstance(current, OperatorNode):
            window = current.param_dict().get("window")
            if window is not None and (not isinstance(window, int) or window <= 0):
                raise ValueError(
                    f"{current.op}: window must be a positive int, got {window!r}"
                )
    if node.lookback >= n_rows:
        raise ValueError(
            f"expression needs {node.lookback} bars of history but only "
            f"{n_rows} rows are available"
        )
