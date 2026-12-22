"""Shared test fixtures."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def index8() -> pd.DatetimeIndex:
    """Eight hourly UTC timestamps."""
    return pd.date_range("2025-01-01", periods=8, freq="h", tz="UTC")


@pytest.fixture
def simple(index8: pd.DatetimeIndex) -> pd.DataFrame:
    """Small deterministic matrix with a NaN gap and a constant column."""
    return pd.DataFrame(
        {
            "BTC": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0],
            "ETH": [8.0, 7.0, 6.0, 5.0, 4.0, 3.0, 2.0, 1.0],
            "SOL": [1.0, np.nan, 3.0, np.nan, 5.0, 6.0, np.nan, 8.0],
            "FLAT": [2.0] * 8,
        },
        index=index8,
    )


@pytest.fixture
def panel() -> pd.DataFrame:
    """Larger pseudo-random panel for statistical checks."""
    rng = np.random.default_rng(42)
    index = pd.date_range("2025-01-01", periods=200, freq="h", tz="UTC")
    columns = ["A", "B", "C", "D", "E"]
    values = rng.standard_normal((200, len(columns))).cumsum(axis=0) + 100.0
    frame = pd.DataFrame(values, index=index, columns=columns)
    # Punch a realistic dynamic-universe hole.
    frame.iloc[50:70, 4] = np.nan
    return frame
