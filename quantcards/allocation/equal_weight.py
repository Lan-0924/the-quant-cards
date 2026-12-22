"""Equal Weight alpha combination (the baseline allocation of the paper).

Each alpha panel is mapped to dollar-neutral, unit-gross positions; the position
vectors are averaged across alphas and re-normalised to unit gross exposure.

Moved verbatim from ``scripts/quantcards/evaluate_alpha_pool.py`` during the 2026-12 consolidation
so that the pipeline scripts and the paper-trading layer share one implementation.
"""

from __future__ import annotations

import pandas as pd

from quantcards.backtest.engine import to_positions


def build_ensemble_weights(panels: list[pd.DataFrame]) -> pd.DataFrame | None:
    """Build equal-weighted, dollar-neutral target weights from a list of alpha panels.

    Args:
        panels: List of evaluated alpha panels.

    Returns:
        Normalized target weight DataFrame (gross exposure 1, dollar-neutral),
        or None if panels list is empty.
    """
    if not panels:
        return None

    # Map each alpha panel to dollar-neutral unit-gross target weights
    weights_list = [to_positions(p) for p in panels]

    # Combine by equal-weighted average across active alphas
    combined = pd.concat(weights_list).groupby(level=0).mean()

    # Re-normalize to ensure unit gross exposure and neutrality
    return to_positions(combined)
