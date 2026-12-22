"""Dataset builder for PattCards Branch A v2 (detector-guided CNN filter).

Extracts causal normalized OHLCV feature tensors and aligned target labels
with strict temporal split assignment, embargo purging, and leakage verification.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import pandas as pd

from shared.paths import PATTCARDS_DETECTOR_DIR
from pattcards.market_data import MarketDataLoader
from pattcards.dataset.features import normalize_ohlcv_window, NUM_CHANNELS
from pattcards.dataset.splits import assign_sample_split, SplitBoundaries


# Detector candidates and simulated trades written by pattcards.simulator.trade_simulator
DATA_DIR = PATTCARDS_DETECTOR_DIR


def build_branch_a_dataset(
    universe_name: str = "Universe20",
    lookback: int = 64,
    loader: Optional[MarketDataLoader] = None,
) -> Dict[str, Any]:
    """Builds Branch A dataset from baseline detector candidates and trade outcomes.
    
    Returns:
        Dictionary containing:
        - 'features': Dict[str, np.ndarray] mapping split ('train', 'val', 'holdout', 'warmup') to (N, C, lookback) tensor.
        - 'labels': Dict[str, np.ndarray] mapping split to (N,) binary labels (1=win, 0=loss).
        - 'metadata': Dict[str, pd.DataFrame] mapping split to sample metadata DataFrame.
        - 'audit_stats': Summary statistics of the dataset.
    """
    if loader is None:
        loader = MarketDataLoader()
        
    pat_file = DATA_DIR / f"{universe_name.lower()}_patterns.parquet"
    trd_file = DATA_DIR / f"{universe_name.lower()}_trades.parquet"
    
    if not pat_file.exists() or not trd_file.exists():
        raise FileNotFoundError(f"Baseline files missing for {universe_name}: {pat_file}, {trd_file}")
        
    pats_df = pd.read_parquet(pat_file)
    trades_df = pd.read_parquet(trd_file)
    
    # Filter to in-universe actionable patterns
    act_pats = pats_df[pats_df["in_universe"] == True].copy().reset_index(drop=True)
    
    # Merge with trades_df by symbol, pattern_type, and break_time
    merged = pd.merge(
        act_pats,
        trades_df[[
            "symbol", "pattern_type", "break_time", "entry_time", "exit_time",
            "duration_bars", "exit_reason", "entry_price", "exit_price",
            "gross_return", "net_return_6bps", "is_win_6bps"
        ]],
        on=["symbol", "pattern_type", "break_time"],
        how="inner",
    )
    
    # Load OHLCV matrices
    o_mat, h_mat, l_mat, c_mat, v_mat = loader.load_ohlcv()
    
    splits_dict = {"train": [], "val": [], "holdout": [], "warmup": [], "purged": []}
    features_dict = {"train": [], "val": [], "holdout": [], "warmup": []}
    labels_dict = {"train": [], "val": [], "holdout": [], "warmup": []}
    meta_dict = {"train": [], "val": [], "holdout": [], "warmup": []}
    
    sym_cache: Dict[str, pd.DataFrame] = {}
    
    for idx, row in merged.iterrows():
        sym = row["symbol"]
        break_t = row["break_time"]
        exit_t = row["exit_time"]
        
        # Split assignment with strict embargo & boundary purge
        split = assign_sample_split(
            decision_time=break_t,
            outcome_resolution_time=exit_t,
        )
        
        if split not in features_dict:
            # Purged or outside split
            splits_dict.get(split, []).append(idx)
            continue
            
        if sym not in sym_cache:
            sym_df = loader.get_symbol_series(sym, o_mat, h_mat, l_mat, c_mat, v_mat)
            if sym_df is None:
                continue
            sym_cache[sym] = sym_df
            
        sym_df = sym_cache[sym]
        
        # Verify decision bar presence
        if break_t not in sym_df.index:
            continue
            
        break_loc = sym_df.index.get_loc(break_t)
        if break_loc < lookback - 1:
            # Insufficient historical lookback
            continue
            
        # Slicing strictly ends at break_loc (t <= break_time)
        window = sym_df.iloc[break_loc - lookback + 1 : break_loc + 1]
        
        # LEAK CHECK: Window must not contain any future bar
        assert window.index[-1] == break_t, f"Lookahead error: window end {window.index[-1]} != break_time {break_t}"
        assert window.index.max() <= break_t, "Future leakage detected in feature window!"
        
        try:
            feat_tensor = normalize_ohlcv_window(
                open_slice=window["open"].to_numpy(),
                high_slice=window["high"].to_numpy(),
                low_slice=window["low"].to_numpy(),
                close_slice=window["close"].to_numpy(),
                volume_slice=window["volume"].to_numpy(),
                lookback=lookback,
            )
        except Exception:
            continue
            
        # Label: 1 if net return after 6 bps is positive, 0 otherwise
        label = 1 if row["net_return_6bps"] > 0 else 0
        
        features_dict[split].append(feat_tensor)
        labels_dict[split].append(label)
        meta_dict[split].append(row.to_dict())
        splits_dict[split].append(idx)
        
    out_features = {}
    out_labels = {}
    out_meta = {}
    
    for s in ["train", "val", "holdout", "warmup"]:
        if features_dict[s]:
            out_features[s] = np.stack(features_dict[s], axis=0)
            out_labels[s] = np.array(labels_dict[s], dtype=np.int64)
            out_meta[s] = pd.DataFrame(meta_dict[s])
        else:
            out_features[s] = np.empty((0, NUM_CHANNELS, lookback), dtype=np.float32)
            out_labels[s] = np.empty((0,), dtype=np.int64)
            out_meta[s] = pd.DataFrame()
            
    audit_stats = {
        "universe": universe_name,
        "lookback": lookback,
        "total_merged_candidates": len(merged),
        "split_counts": {s: len(out_labels[s]) for s in out_labels},
        "purged_count": len(splits_dict["purged"]),
        "class_balance_train": float(out_labels["train"].mean()) if len(out_labels["train"]) > 0 else 0.0,
        "class_balance_val": float(out_labels["val"].mean()) if len(out_labels["val"]) > 0 else 0.0,
        "class_balance_holdout": float(out_labels["holdout"].mean()) if len(out_labels["holdout"]) > 0 else 0.0,
    }
    
    return {
        "features": out_features,
        "labels": out_labels,
        "metadata": out_meta,
        "audit_stats": audit_stats,
    }

