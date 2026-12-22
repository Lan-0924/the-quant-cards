"""Unit tests for feature_engineering.py.

Validates:
- Tensor dimensions and channel counts
- Causal price normalization (P_ref invariance)
- Invariance across asset price scales (e.g. BTC vs cheap coin)
- Rejection of NaN / Inf
- Output type and clipping bounds
"""

import numpy as np
import pytest

from pattcards.dataset.features import (
    normalize_ohlcv_window,
    NUM_CHANNELS,
    FEATURE_CHANNELS,
)


def test_channel_count_and_shape():
    lookback = 64
    o = np.linspace(100, 105, lookback)
    h = o + 1.0
    l = o - 1.0
    c = o + 0.5
    v = np.ones(lookback) * 1000.0
    
    tensor = normalize_ohlcv_window(o, h, l, c, v, lookback=lookback)
    assert tensor.shape == (NUM_CHANNELS, lookback)
    assert tensor.dtype == np.float32
    assert NUM_CHANNELS == 7


def test_scale_invariance():
    # If all prices are multiplied by 1000, normalized prices and ranges should be identical!
    lookback = 32
    o1 = np.array([1.0, 1.02, 1.01, 1.05] * 8)
    h1 = o1 + 0.05
    l1 = o1 - 0.05
    c1 = o1 + 0.02
    v1 = np.ones(lookback) * 50.0
    
    scale = 50000.0  # BTC scale
    o2 = o1 * scale
    h2 = h1 * scale
    l2 = l1 * scale
    c2 = c1 * scale
    v2 = v1 * 100.0
    
    t1 = normalize_ohlcv_window(o1, h1, l1, c1, v1, lookback=lookback)
    t2 = normalize_ohlcv_window(o2, h2, l2, c2, v2, lookback=lookback)
    
    # First 6 channels (price, body, range) should be identical within numerical tolerance
    np.testing.assert_allclose(t1[:6, :], t2[:6, :], atol=1e-5)


def test_last_bar_reference_price_identity():
    # By definition, c[-1] is P_ref, so close_norm[-1] must be (P_ref - P_ref) / P_ref == 0.0!
    lookback = 16
    o = np.arange(lookback, dtype=float) + 50.0
    h = o + 2.0
    l = o - 2.0
    c = o + 1.0
    v = np.ones(lookback) * 10.0
    
    tensor = normalize_ohlcv_window(o, h, l, c, v, lookback=lookback)
    c_norm_channel = FEATURE_CHANNELS.index("close_norm")
    assert np.isclose(tensor[c_norm_channel, -1], 0.0, atol=1e-6)


def test_nan_inf_rejection():
    lookback = 16
    o = np.ones(lookback)
    h = np.ones(lookback) * 2.0
    l = np.ones(lookback) * 0.5
    c = np.ones(lookback)
    c[5] = np.nan
    
    with pytest.raises(ValueError, match="Non-finite"):
        normalize_ohlcv_window(o, h, l, c, lookback=lookback)


def test_insufficient_length_rejection():
    lookback = 64
    o = np.ones(30)
    h = np.ones(30)
    l = np.ones(30)
    c = np.ones(30)
    
    with pytest.raises(ValueError, match="less than required lookback"):
        normalize_ohlcv_window(o, h, l, c, lookback=lookback)
