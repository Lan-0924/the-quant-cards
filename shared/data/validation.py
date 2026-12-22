"""Data-contract validation for wide feature matrices.

Moved verbatim from ``quantcard/operators/utils.py`` during the 2026-12 consolidation so
that the data layer (:mod:`shared.data`) does not depend on the operator library.
:mod:`quantcards.operators.utils` re-exports it.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

Matrix = pd.DataFrame


def validate_matrix(x: Any, name: str = "x") -> Matrix:
    """Validate a feature matrix against the canonical data contract.

    Checks the preconditions every rolling operator silently depends on
    (spec addendum A7). Called once when a matrix enters the system — not inside
    each operator, where it would be pure overhead in an AutoAlpha inner loop.

    Raises:
        TypeError: If ``x`` is not a DataFrame.
        ValueError: If the index is not unique and monotonically increasing, or
            columns are not unique.
    """
    if not isinstance(x, pd.DataFrame):
        raise TypeError(f"{name} must be a pandas DataFrame, got {type(x).__name__}")
    if not x.index.is_unique:
        raise ValueError(f"{name}: index must be unique (found duplicate timestamps)")
    if not x.index.is_monotonic_increasing:
        raise ValueError(
            f"{name}: index must be monotonically increasing; rolling operators "
            "would otherwise mix future data into past windows"
        )
    if not x.columns.is_unique:
        raise ValueError(f"{name}: columns must be unique (found duplicate symbols)")
    return x
