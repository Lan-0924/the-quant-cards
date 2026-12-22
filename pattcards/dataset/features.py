"""Causal Feature Engineering and Window Normalization.

Strictly causal feature computation for 1D CNN architectures:
- Price normalization is self-contained within each window relative to the last bar close P_ref = close[-1].
- Volume is normalized via rolling log-transform and window z-score.
- No global statistics or future information are used.
- Ensures coin-scale invariance (e.g. BTC vs small altcoins).
"""

from __future__ import annotations

import numpy as np
from typing import Tuple, Optional


FEATURE_CHANNELS = [
    "open_norm",
    "high_norm",
    "low_norm",
    "close_norm",
    "body_norm",
    "range_norm",
    "volume_norm",
]
NUM_CHANNELS = len(FEATURE_CHANNELS)


def normalize_ohlcv_window(
    open_slice: np.ndarray,
    high_slice: np.ndarray,
    low_slice: np.ndarray,
    close_slice: np.ndarray,
    volume_slice: Optional[np.ndarray] = None,
    lookback: int = 64,
) -> np.ndarray:
    """Transforms a raw OHLCV window into a causal, scale-invariant feature tensor.
    
    Args:
        open_slice: 1D array of Open prices (length >= lookback).
        high_slice: 1D array of High prices (length >= lookback).
        low_slice: 1D array of Low prices (length >= lookback).
        close_slice: 1D array of Close prices (length >= lookback).
        volume_slice: Optional 1D array of Volume values (length >= lookback).
        lookback: Exact number of lookback bars (default: 64).
        
    Returns:
        np.ndarray of shape (C, lookback) and dtype float32,
        where C is NUM_CHANNELS (7 channels: O, H, L, C, Body, Range, Volume).
        
    Raises:
        ValueError: If input length is insufficient, prices are non-positive,
                    or NaN/Inf values are present.
    """
    n = len(close_slice)
    if n < lookback:
        raise ValueError(f"Input window length {n} is less than required lookback {lookback}.")
        
    # Extract the exact lookback window ending at the decision bar
    o = np.asarray(open_slice[-lookback:], dtype=np.float64)
    h = np.asarray(high_slice[-lookback:], dtype=np.float64)
    l = np.asarray(low_slice[-lookback:], dtype=np.float64)
    c = np.asarray(close_slice[-lookback:], dtype=np.float64)
    
    # Check for NaN / Inf
    if not (np.isfinite(o).all() and np.isfinite(h).all() and np.isfinite(l).all() and np.isfinite(c).all()):
        raise ValueError("Non-finite (NaN or Inf) price values detected in input window.")
        
    p_ref = c[-1]  # Decision bar close price (P_ref > 0)
    if p_ref <= 0.0 or not np.isfinite(p_ref):
        raise ValueError(f"Invalid reference price p_ref={p_ref}; must be positive.")
        
    # Relative price transformations
    o_norm = (o - p_ref) / p_ref
    h_norm = (h - p_ref) / p_ref
    l_norm = (l - p_ref) / p_ref
    c_norm = (c - p_ref) / p_ref
    
    # Candle mechanics
    body_norm = (c - o) / p_ref
    range_norm = (h - l) / p_ref
    
    # Volume normalization
    if volume_slice is not None and len(volume_slice) >= lookback:
        v = np.asarray(volume_slice[-lookback:], dtype=np.float64)
        v = np.nan_to_num(v, nan=0.0, posinf=0.0, neginf=0.0)
        v = np.maximum(v, 0.0)
        log_v = np.log1p(v)
        v_mean = np.mean(log_v)
        v_std = np.std(log_v)
        if v_std > 1e-8:
            v_norm = (log_v - v_mean) / v_std
        else:
            v_norm = np.zeros_like(log_v)
    else:
        v_norm = np.zeros_like(c_norm)
        
    # Clip extreme values to prevent exploding gradients
    o_norm = np.clip(o_norm, -2.0, 2.0)
    h_norm = np.clip(h_norm, -2.0, 2.0)
    l_norm = np.clip(l_norm, -2.0, 2.0)
    c_norm = np.clip(c_norm, -2.0, 2.0)
    body_norm = np.clip(body_norm, -1.0, 1.0)
    range_norm = np.clip(range_norm, 0.0, 2.0)
    v_norm = np.clip(v_norm, -4.0, 4.0)
    
    tensor = np.stack([
        o_norm,
        h_norm,
        l_norm,
        c_norm,
        body_norm,
        range_norm,
        v_norm,
    ], axis=0).astype(np.float32)
    
    return tensor
