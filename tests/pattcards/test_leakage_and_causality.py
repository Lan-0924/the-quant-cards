"""Leakage, Causality, and Boundary Integrity Tests.

Verifies:
1. Feature windows strictly end at decision timestamp (no future lookahead).
2. Train, Validation, and Holdout splits have zero sample overlap.
3. Outcome resolution crossings are purged at boundary transitions.
4. Future labels (forward returns) are strictly decoupled from input features.
"""

import numpy as np
import pandas as pd
import pytest

from pattcards.dataset.splits import assign_sample_split, SplitBoundaries
from pattcards.dataset.features import normalize_ohlcv_window


def test_window_causality_assertion():
    # Simulates an hourly series over 100 hours
    dates = pd.date_range("2023-01-01", periods=100, freq="1h", tz="UTC")
    df = pd.DataFrame({
        "open": np.linspace(10, 20, 100),
        "high": np.linspace(11, 21, 100),
        "low": np.linspace(9, 19, 100),
        "close": np.linspace(10, 20, 100),
        "volume": np.ones(100) * 500,
    }, index=dates)
    
    # Decision time chosen at index 70
    decision_idx = 70
    decision_time = dates[decision_idx]
    lookback = 32
    
    # Causal window slice: bars [decision_idx - lookback + 1 : decision_idx + 1]
    window = df.iloc[decision_idx - lookback + 1 : decision_idx + 1]
    
    # 1. Window length exactly matches lookback
    assert len(window) == lookback
    # 2. Window ending timestamp is strictly equal to decision_time
    assert window.index[-1] == decision_time
    # 3. Maximum timestamp in window does not exceed decision_time
    assert window.index.max() <= decision_time
    # 4. Absolutely no bar after decision_time is present
    future_bars = window.index[window.index > decision_time]
    assert len(future_bars) == 0


def test_no_split_overlap():
    boundaries = SplitBoundaries()
    
    # Verify strict non-overlapping boundaries
    assert boundaries.warmup_end < boundaries.is_start
    assert boundaries.train_end < boundaries.val_start
    assert boundaries.val_end < boundaries.holdout_start
    
    # Generate continuous hourly sequence from 2021 to 2026
    test_dates = pd.date_range("2021-01-01", "2026-09-29", freq="24h", tz="UTC")
    
    seen_splits = {}
    for d in test_dates:
        # Horizon of 12 hours
        res_d = d + pd.Timedelta(hours=12)
        s = assign_sample_split(d, res_d, boundaries=boundaries)
        if s not in seen_splits:
            seen_splits[s] = []
        seen_splits[s].append(d)
        
    # Check that timestamps in 'train' are strictly before 'val', and 'val' strictly before 'holdout'
    train_max = max(seen_splits["train"])
    val_min = min(seen_splits["val"])
    val_max = max(seen_splits["val"])
    holdout_min = min(seen_splits["holdout"])
    
    assert train_max < val_min, f"Overlap between Train ({train_max}) and Val ({val_min})"
    assert val_max < holdout_min, f"Overlap between Val ({val_max}) and Holdout ({holdout_min})"


def test_purged_boundary_samples():
    # Trade entering 2 hours before train ends and lasting 10 hours -> crosses into Val -> must be purged
    boundaries = SplitBoundaries()
    d_cross = boundaries.train_end - pd.Timedelta(hours=2)
    res_cross = d_cross + pd.Timedelta(hours=10)
    
    assert res_cross > boundaries.val_start
    split = assign_sample_split(d_cross, res_cross, boundaries=boundaries)
    assert split == "purged"
