"""PCA-based quality-diversity similarity (AutoAlpha section 5.5).

Exact pairwise alpha similarity is the mean per-timestamp cross-sectional
correlation

    sim(i, j) = (1/T) * sum_t corr(a_i[t, :], a_j[t, :])

which costs ``O(n * p * T)`` against a record of ``p`` alphas — untenable as the
record grows.

The approximation represents each alpha by the **first principal component** of
its ``T x n`` value matrix and defines similarity as the Pearson correlation of
two alphas' first PCs. That drops the cost to ``O(p * T)`` per new candidate.

The approximation is only trusted in the high-similarity regime, which is the
only regime it is used in: the paper reports MAE 0.092 where true similarity
> 0.7, and 0.125 where PCA-similarity > 0.9.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

_EPS = 1e-12

#: Reject a candidate whose PCA-similarity to any recorded alpha exceeds this.
DEFAULT_PCA_THRESHOLD: float = 0.9
#: A group of alphas counts as diverse when every *true* pairwise similarity is
#: below this.
DEFAULT_TRUE_THRESHOLD: float = 0.7


def first_principal_component(
    panel: pd.DataFrame, *, n_iter: int = 32, seed: int = 0
) -> np.ndarray:
    """First principal component of an alpha's value matrix.

    Computed with the power method on the ``T x T`` Gram matrix implicitly, via
    repeated matrix-vector products, so no ``n x n`` covariance is formed.

    Args:
        panel: ``T x n`` alpha values (rows = timestamps, columns = symbols).
        n_iter: Power-method iterations.
        seed: RNG seed for the starting vector, keeping results deterministic.

    Returns:
        Length-``T`` score vector: the projection of each timestamp's
        cross-section onto the leading component. NaN cells are treated as 0
        after per-row centring, which is the natural choice here because a
        centred cross-section has mean 0.
    """
    values = panel.to_numpy(dtype="float64", copy=True)
    # Centre each timestamp's cross-section; a missing asset then contributes
    # nothing rather than biasing the projection. All-NaN rows are handled
    # explicitly: np.nanmean would warn on an empty slice.
    finite = np.isfinite(values)
    row_sum = np.where(finite, values, 0.0).sum(axis=1)
    row_count = finite.sum(axis=1)
    row_mean = np.divide(
        row_sum, row_count, out=np.zeros_like(row_sum), where=row_count > 0
    )
    values = values - row_mean[:, None]
    values[~np.isfinite(values)] = 0.0

    n_cols = values.shape[1]
    if n_cols == 0 or values.size == 0:
        return np.zeros(values.shape[0], dtype="float64")

    rng = np.random.default_rng(seed)
    vector = rng.standard_normal(n_cols)
    norm = np.linalg.norm(vector)
    if norm <= _EPS:
        return np.zeros(values.shape[0], dtype="float64")
    vector /= norm

    for _ in range(n_iter):
        # v <- A^T (A v), normalised: the power method on A^T A.
        projected = values @ vector
        vector = values.T @ projected
        norm = np.linalg.norm(vector)
        if norm <= _EPS:
            return np.zeros(values.shape[0], dtype="float64")
        vector /= norm

    scores = values @ vector
    return np.asarray(scores, dtype="float64")


def _standardize(vector: np.ndarray) -> np.ndarray:
    """Zero-mean, unit-norm version of ``vector``, or zeros if degenerate."""
    centered = vector - vector.mean()
    norm = np.linalg.norm(centered)
    if norm <= _EPS:
        return np.zeros_like(centered)
    return centered / norm


class DiversityRecord:
    """Record of accepted alpha signatures, used to reject redundant candidates.

    Stores only the standardised first-PC vector per alpha, so memory is
    ``O(p * T)`` floats rather than ``O(p * T * n)``.

    Args:
        threshold: PCA-similarity above which a candidate counts as redundant.
    """

    def __init__(self, threshold: float = DEFAULT_PCA_THRESHOLD) -> None:
        if not 0.0 < threshold <= 1.0:
            raise ValueError(f"threshold must be in (0, 1], got {threshold}")
        self.threshold = threshold
        self._signatures: list[np.ndarray] = []
        self._ids: list[str] = []

    def __len__(self) -> int:
        return len(self._signatures)

    @staticmethod
    def signature(panel: pd.DataFrame, *, seed: int = 0) -> np.ndarray:
        """Standardised first-PC signature for a panel."""
        return _standardize(first_principal_component(panel, seed=seed))

    def max_similarity(self, signature: np.ndarray) -> float:
        """Largest ``|PCA-similarity|`` between ``signature`` and the record.

        Returns:
            0.0 when the record is empty.
        """
        if not self._signatures:
            return 0.0
        if np.linalg.norm(signature) <= _EPS:
            return 0.0
        matrix = np.vstack(self._signatures)
        # Both sides are unit-norm and centred, so the dot product *is* the
        # Pearson correlation.
        similarities = np.abs(matrix @ signature)
        return float(np.nanmax(similarities))

    def is_redundant(self, signature: np.ndarray) -> tuple[bool, float]:
        """Whether a signature is too close to an existing record entry.

        Returns:
            ``(redundant, max_similarity)``.
        """
        similarity = self.max_similarity(signature)
        return similarity > self.threshold, similarity

    def add(self, alpha_id: str, signature: np.ndarray) -> None:
        """Append a signature to the record."""
        self._signatures.append(signature)
        self._ids.append(alpha_id)

    def ids(self) -> tuple[str, ...]:
        """Recorded alpha ids, in insertion order."""
        return tuple(self._ids)


def true_similarity(a: pd.DataFrame, b: pd.DataFrame) -> float:
    """Exact mean per-timestamp cross-sectional correlation between two alphas.

    This is the ``O(n * T)`` reference definition. Used for final pool-diversity
    verification, where accuracy matters more than speed — the PCA approximation
    is for the inner search loop.

    Args:
        a: First alpha panel.
        b: Second alpha panel.

    Returns:
        Mean correlation over timestamps with at least 3 common valid symbols,
        or NaN if there are none.
    """
    left, right = a.align(b, join="inner")
    both = left.notna() & right.notna()
    left = left.where(both)
    right = right.where(both)

    lc = left.sub(left.mean(axis=1), axis=0)
    rc = right.sub(right.mean(axis=1), axis=0)
    numerator = (lc * rc).sum(axis=1)
    denominator = np.sqrt((lc**2).sum(axis=1) * (rc**2).sum(axis=1))

    correlation = numerator / denominator.where(denominator > _EPS)
    correlation = correlation.where(both.sum(axis=1) >= 3)
    clean = correlation.dropna()
    return float(clean.mean()) if not clean.empty else float("nan")


def is_diverse_group(
    panels: dict[str, pd.DataFrame],
    threshold: float = DEFAULT_TRUE_THRESHOLD,
) -> tuple[bool, float]:
    """Check a group of alphas for pairwise diversity using exact similarity.

    Args:
        panels: Mapping of alpha id to value panel.
        threshold: Maximum tolerated pairwise similarity.

    Returns:
        ``(diverse, max_pairwise_similarity)``.
    """
    ids = list(panels)
    worst = 0.0
    for i, left in enumerate(ids):
        for right in ids[i + 1 :]:
            similarity = abs(true_similarity(panels[left], panels[right]))
            if np.isfinite(similarity):
                worst = max(worst, similarity)
    return worst < threshold, worst
