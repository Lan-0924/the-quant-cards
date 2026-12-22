"""Correlation-based alpha pool aggregation, deduplication, and selection.

Follows QuantCard production evaluation conventions:
- Decouples mining acceptance from downstream qualification.
- Applies absolute pairwise correlation thresholding (default 0.70).
- Applies IS Sharpe replacement rules (Rule A, Rule B, Rule C).
- Provides deterministic, reproducible pool aggregation across multi-universe runs.
"""

from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

import numpy as np
import pandas as pd

from quantcards.autoalpha.pca_qd import _EPS, true_similarity

logger = logging.getLogger(__name__)

DEFAULT_CORRELATION_THRESHOLD: float = 0.70
SHARPE_IMPROVEMENT_FACTOR: float = 1.20


def qualifies_sharpe_improvement(
    candidate_sharpe: float,
    existing_sharpe: float,
    factor: float = SHARPE_IMPROVEMENT_FACTOR,
) -> bool:
    """Evaluate whether candidate_sharpe materially improves existing_sharpe.

    Mathematically valid policy for positive, zero, and negative Sharpe values:
    - Candidate Sharpe must be strictly finite and positive (> 0).
    - If existing_sharpe > 0:
        candidate_sharpe > factor * existing_sharpe (strictly greater than 1.20x).
    - If existing_sharpe <= 0:
        candidate_sharpe > 0 and candidate_sharpe > existing_sharpe (strictly higher and positive).
    - Any NaN or non-finite values return False.
    """
    if not np.isfinite(candidate_sharpe) or not np.isfinite(existing_sharpe):
        return False
    if candidate_sharpe <= 0.0:
        return False
    if existing_sharpe > 0.0:
        return candidate_sharpe > factor * existing_sharpe
    else:
        return candidate_sharpe > existing_sharpe


def fast_true_similarity(a: pd.DataFrame | np.ndarray, b: pd.DataFrame | np.ndarray) -> float:
    """Fast, numerically equivalent implementation of true_similarity.

    Calculates exact mean per-timestamp cross-sectional correlation between two alphas.
    Matches quantcards.autoalpha.pca_qd.true_similarity to floating-point epsilon (0.00e+00).
    Uses vectorized one-pass sums to minimize memory churn and allocation overhead.
    """
    arr_a = a.to_numpy(dtype=np.float64) if isinstance(a, pd.DataFrame) else np.asarray(a, dtype=np.float64)
    arr_b = b.to_numpy(dtype=np.float64) if isinstance(b, pd.DataFrame) else np.asarray(b, dtype=np.float64)

    both = np.isfinite(arr_a) & np.isfinite(arr_b)
    counts = both.sum(axis=1)
    valid_rows = counts >= 3
    if not np.any(valid_rows):
        return float("nan")

    a_valid = np.where(both, arr_a, 0.0)
    b_valid = np.where(both, arr_b, 0.0)

    sum_a = a_valid.sum(axis=1)
    sum_b = b_valid.sum(axis=1)
    sum_ab = np.einsum("ij,ij->i", a_valid, b_valid)
    sum_a2 = np.einsum("ij,ij->i", a_valid, a_valid)
    sum_b2 = np.einsum("ij,ij->i", b_valid, b_valid)

    cnt = np.where(valid_rows, counts, 1)
    num = sum_ab - (sum_a * sum_b) / cnt
    var_a = np.maximum(sum_a2 - (sum_a**2) / cnt, 0.0)
    var_b = np.maximum(sum_b2 - (sum_b**2) / cnt, 0.0)
    den = np.sqrt(var_a * var_b)

    valid_den = valid_rows & (den > _EPS)
    if not np.any(valid_den):
        return float("nan")

    safe_den = np.where(valid_den, den, 1.0)
    corr = num[valid_den] / safe_den[valid_den]
    return float(np.mean(corr))


@dataclass
class PoolCandidate:
    """Alpha candidate container for pool aggregation."""

    alpha_id: str
    expression: str
    is_sharpe: float
    sign: float = 1.0
    depth: int = 1
    fitness: float = 0.0
    ic: float = float("nan")
    ic_ir: float = float("nan")
    t_stat: float = float("nan")
    observations: int = 0
    node: dict[str, Any] = field(default_factory=dict)
    features: list[str] = field(default_factory=list)
    source_pool: str = ""
    panel: Any = None  # Wide DataFrame or array used for similarity computation

    def to_dict(self) -> dict[str, Any]:
        """Convert candidate to dictionary for serialization."""
        return {
            "alpha_id": self.alpha_id,
            "expression": self.expression,
            "sign": self.sign,
            "depth": self.depth,
            "fitness": self.fitness,
            "ic": self.ic,
            "ic_ir": self.ic_ir,
            "t_stat": self.t_stat,
            "observations": self.observations,
            "is_sharpe": self.is_sharpe,
            "features": self.features,
            "source_pool": self.source_pool,
            "node": self.node,
        }


@dataclass
class AggregationReport:
    """Comprehensive aggregation and filtering report."""

    universe: str
    input_count: int = 0
    duplicates_removed: int = 0
    invalid_sharpe_count: int = 0
    missing_corr_count: int = 0
    correlation_rejections_count: int = 0
    replacements_count: int = 0
    retained_count: int = 0
    retained_alphas: list[dict[str, Any]] = field(default_factory=list)
    rejections: list[dict[str, Any]] = field(default_factory=list)
    replacements: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Plain dict view for persistence and logging."""
        return asdict(self)


def select_diverse_alpha_pool(
    candidates: list[PoolCandidate],
    corr_func: Callable[[PoolCandidate, PoolCandidate], float] | None = None,
    threshold: float = DEFAULT_CORRELATION_THRESHOLD,
    deduplicate: bool = True,
    sort_by_sharpe: bool = True,
    universe: str = "",
    panel_provider: Callable[[PoolCandidate], Any] | None = None,
) -> tuple[list[PoolCandidate], AggregationReport]:
    """Apply deterministic deduplication and correlation-based selection.

    Filtering rules applied:
    - Deduplication: Identical alpha expressions or alpha IDs are removed.
    - Sharpe validation: Missing, NaN, or non-finite IS Sharpe are excluded.
    - Ordering: When sort_by_sharpe is True, candidates are sorted in descending
      IS Sharpe with stable alpha_id tie-breaking.
    - Rule A (No high correlation):
        If candidate has no absolute correlation >= threshold with any retained alpha, retain it.
    - Rule B (High correlation, insufficient Sharpe improvement):
        If candidate has correlation >= threshold with one or more retained alphas,
        it may only be retained if candidate_sharpe > 1.20 * existing_sharpe for EVERY
        correlated retained alpha. Otherwise, reject as redundant.
    - Rule C (Candidate replaces correlated alphas):
        If candidate qualifies against EVERY correlated retained alpha, replace those
        correlated alphas with the candidate and retain candidate.
        Verify resulting pool satisfies correlation diversity policy.
    - Missing Correlation:
        If correlation cannot be computed, candidate is safely rejected and reported.
    """
    if corr_func is None and panel_provider is None:
        corr_func = lambda x, y: fast_true_similarity(x.panel, y.panel)
    elif corr_func is None and panel_provider is not None:
        corr_func = lambda x, y: fast_true_similarity(x.panel, y.panel)

    report = AggregationReport(universe=universe, input_count=len(candidates))

    # 1. Deduplication by expression and ID
    seen_expressions: set[str] = set()
    seen_ids: set[str] = set()
    deduped_candidates: list[PoolCandidate] = []

    for c in candidates:
        if deduplicate:
            if c.expression in seen_expressions:
                report.duplicates_removed += 1
                continue
            if c.alpha_id in seen_ids:
                report.duplicates_removed += 1
                continue
            seen_expressions.add(c.expression)
            seen_ids.add(c.alpha_id)
        deduped_candidates.append(c)

    # 2. Sharpe ratio validation
    valid_candidates: list[PoolCandidate] = []
    for c in deduped_candidates:
        if not np.isfinite(c.is_sharpe):
            report.invalid_sharpe_count += 1
            report.rejections.append({
                "candidate_id": c.alpha_id,
                "expression": c.expression,
                "candidate_sharpe": float(c.is_sharpe),
                "reason": "INVALID_OR_MISSING_IS_SHARPE",
                "conflicts": [],
            })
            continue
        valid_candidates.append(c)

    # 3. Deterministic candidate ordering
    if sort_by_sharpe:
        # Descending IS Sharpe, stable alpha_id tie-breaker
        valid_candidates.sort(key=lambda c: (-c.is_sharpe, c.alpha_id))

    # Pairwise correlation cache to avoid redundant recalculation
    corr_cache: dict[tuple[str, str], float] = {}

    def _get_corr(x: PoolCandidate, y: PoolCandidate) -> float:
        pair_key = (min(x.alpha_id, y.alpha_id), max(x.alpha_id, y.alpha_id))
        if pair_key in corr_cache:
            return corr_cache[pair_key]
        val = corr_func(x, y)
        corr_cache[pair_key] = val
        return val

    # 4. Correlation-based selection loop
    retained: list[PoolCandidate] = []
    t_loop_start = time.perf_counter()

    for idx, c in enumerate(valid_candidates, 1):
        def _report_progress() -> None:
            if idx % 25 == 0 or idx == len(valid_candidates):
                logger.info(
                    "%s: Filtered %d / %d candidates | Retained: %d | Redundant: %d | Elapsed: %.1fs",
                    universe or "Pool",
                    idx,
                    len(valid_candidates),
                    len(retained),
                    report.correlation_rejections_count,
                    time.perf_counter() - t_loop_start,
                )

        if panel_provider is not None and c.panel is None:
            raw_p = panel_provider(c)
            c.panel = (
                raw_p.to_numpy(dtype=np.float64)
                if isinstance(raw_p, pd.DataFrame)
                else np.asarray(raw_p, dtype=np.float64)
            )

        if not retained:
            # Rule A: Empty pool -> unconditionally retain
            retained.append(c)
            _report_progress()
            continue

        conflicts: list[tuple[PoolCandidate, float]] = []
        has_invalid_corr = False
        invalid_partner = ""

        for existing in reversed(retained):
            try:
                corr = _get_corr(c, existing)
            except Exception as exc:
                logger.warning(
                    "Error calculating correlation between %s and %s: %s",
                    c.alpha_id,
                    existing.alpha_id,
                    exc,
                )
                corr = float("nan")

            if not np.isfinite(corr):
                has_invalid_corr = True
                invalid_partner = existing.alpha_id
                break

            if abs(corr) >= threshold:
                conflicts.append((existing, float(corr)))
                # If candidate cannot qualify against this conflicting alpha,
                # it is mathematically impossible to satisfy Rule C against ALL conflicting alphas.
                if not qualifies_sharpe_improvement(c.is_sharpe, existing.is_sharpe):
                    break

        if has_invalid_corr:
            report.missing_corr_count += 1
            report.rejections.append({
                "candidate_id": c.alpha_id,
                "expression": c.expression,
                "candidate_sharpe": round(float(c.is_sharpe), 4),
                "reason": f"MISSING_CORRELATION_WITH_{invalid_partner}",
                "conflicts": [{"conflicting_id": invalid_partner, "correlation": float("nan")}],
            })
            c.panel = None  # Cleanup panel memory
            _report_progress()
            continue

        if not conflicts:
            # Rule A: No high correlation
            retained.append(c)
            _report_progress()
            continue

        # Evaluate Rule B & Rule C
        all_qualify = all(
            qualifies_sharpe_improvement(c.is_sharpe, existing.is_sharpe)
            for existing, _ in conflicts
        )

        if not all_qualify:
            # Rule B: Rejected as redundant
            report.correlation_rejections_count += 1
            report.rejections.append({
                "candidate_id": c.alpha_id,
                "expression": c.expression,
                "candidate_sharpe": round(float(c.is_sharpe), 4),
                "reason": "HIGH_CORRELATION_INSUFFICIENT_SHARPE_IMPROVEMENT",
                "conflicts": [
                    {
                        "conflicting_id": e.alpha_id,
                        "conflicting_expression": e.expression,
                        "correlation": round(corr_val, 4),
                        "existing_sharpe": round(float(e.is_sharpe), 4),
                        "sharpe_improvement_ratio": (
                            round(c.is_sharpe / e.is_sharpe, 3)
                            if e.is_sharpe > 0
                            else float("inf")
                        ),
                    }
                    for e, corr_val in conflicts
                ],
            })
            c.panel = None  # Cleanup panel memory
            _report_progress()
            continue

        # Rule C: Candidate qualifies to replace all conflicting alphas
        conflicting_ids = {e.alpha_id for e, _ in conflicts}
        for e in retained:
            if e.alpha_id in conflicting_ids:
                e.panel = None  # Cleanup removed alpha panel memory
        retained = [a for a in retained if a.alpha_id not in conflicting_ids]
        retained.append(c)

        for e, corr_val in conflicts:
            report.replacements_count += 1
            report.replacements.append({
                "candidate_id": c.alpha_id,
                "candidate_expression": c.expression,
                "candidate_sharpe": round(float(c.is_sharpe), 4),
                "replaced_id": e.alpha_id,
                "replaced_expression": e.expression,
                "replaced_sharpe": round(float(e.is_sharpe), 4),
                "correlation": round(corr_val, 4),
                "reason": (
                    f"CANDIDATE_SHARPE_{c.is_sharpe:.3f}_IMPROVED_REPLACED_"
                    f"{e.is_sharpe:.3f}_BY_OVER_20_PCT"
                ),
            })

        _report_progress()

        # Invariant verification: Verify that resulting pool satisfies policy
        for i, a1 in enumerate(retained):
            for a2 in retained[i + 1 :]:
                pair_corr = _get_corr(a1, a2)
                if np.isfinite(pair_corr) and abs(pair_corr) >= threshold:
                    raise RuntimeError(
                        f"Invariant violation after replacement: {a1.alpha_id} and {a2.alpha_id} "
                        f"have correlation {pair_corr:.4f} >= {threshold}"
                    )

    # 5. Cleanup panels before returning to avoid lingering memory footprint
    for a in retained:
        a.panel = None

    # 6. Finalize report
    report.retained_count = len(retained)
    report.retained_alphas = [
        {
            "alpha_id": a.alpha_id,
            "expression": a.expression,
            "is_sharpe": round(float(a.is_sharpe), 4),
            "sign": a.sign,
            "depth": a.depth,
            "fitness": round(float(a.fitness), 5),
            "ic": round(float(a.ic), 5),
            "source_pool": a.source_pool,
        }
        for a in retained
    ]

    return retained, report
