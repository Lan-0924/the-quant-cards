"""Temporal Split and Leakage Control Utilities.

Provides canonical temporal partitions, purge/embargo boundaries,
and split assignment for train, validation, and holdout datasets.

Partitions:
- Warm-up: Historical data < 2022-01-01 (0 PnL attribution, not in IS training)
- In-Sample (IS) Train: 2022-01-01 00:00:00 UTC through 2024-12-31 23:59:59 UTC
- In-Sample (IS) Validation: 2025-01-01 00:00:00 UTC through 2026-03-31 23:59:59 UTC
- Final Holdout (Test): 2026-04-01 00:00:00 UTC through 2026-09-29 23:59:59 UTC (Strictly Quarantined)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional, Tuple
import pandas as pd


# Canonical timestamps (UTC)
T_WARMUP_START = pd.Timestamp("2021-01-01 00:00:00", tz="UTC")
T_WARMUP_END = pd.Timestamp("2021-12-31 23:59:59.999", tz="UTC")

T_IS_START = pd.Timestamp("2022-01-01 00:00:00", tz="UTC")
T_IS_TRAIN_END = pd.Timestamp("2024-12-31 23:59:59.999", tz="UTC")

T_IS_VAL_START = pd.Timestamp("2025-01-01 00:00:00", tz="UTC")
T_IS_VAL_END = pd.Timestamp("2026-03-31 23:59:59.999", tz="UTC")
T_IS_END = T_IS_VAL_END

T_HOLDOUT_START = pd.Timestamp("2026-04-01 00:00:00", tz="UTC")
T_HOLDOUT_END = pd.Timestamp("2026-09-29 23:59:59.999", tz="UTC")


SplitType = Literal["warmup", "train", "val", "holdout", "purged", "outside"]


@dataclass(frozen=True)
class SplitBoundaries:
    """Immutable configuration container for research partition boundaries."""
    warmup_start: pd.Timestamp = T_WARMUP_START
    warmup_end: pd.Timestamp = T_WARMUP_END
    is_start: pd.Timestamp = T_IS_START
    train_end: pd.Timestamp = T_IS_TRAIN_END
    val_start: pd.Timestamp = T_IS_VAL_START
    val_end: pd.Timestamp = T_IS_VAL_END
    holdout_start: pd.Timestamp = T_HOLDOUT_START
    holdout_end: pd.Timestamp = T_HOLDOUT_END


def assign_sample_split(
    decision_time: pd.Timestamp,
    outcome_resolution_time: Optional[pd.Timestamp] = None,
    embargo_bars: int = 24,
    boundaries: Optional[SplitBoundaries] = None,
) -> SplitType:
    """Assigns a sample to a temporal split with strict boundary purging.
    
    Args:
        decision_time: Timestamp of the decision bar close (when signal is formed).
        outcome_resolution_time: Timestamp when trade or forward horizon ends.
            If provided, samples whose outcome crosses a split boundary are purged.
        embargo_bars: Safety buffer in hours before split boundary if resolution time is unknown.
        boundaries: Split boundaries configuration.
        
    Returns:
        SplitType string ('warmup', 'train', 'val', 'holdout', 'purged', 'outside').
    """
    b = boundaries or SplitBoundaries()
    t = pd.to_datetime(decision_time, utc=True)
    
    if t < b.warmup_start or t > b.holdout_end:
        return "outside"
        
    if t <= b.warmup_end:
        # Check if warm-up trade crosses into IS
        if outcome_resolution_time is not None:
            t_res = pd.to_datetime(outcome_resolution_time, utc=True)
            if t_res >= b.is_start:
                return "purged"
        return "warmup"
        
    if b.is_start <= t <= b.train_end:
        # Train split
        if outcome_resolution_time is not None:
            t_res = pd.to_datetime(outcome_resolution_time, utc=True)
            if t_res >= b.val_start:
                return "purged"  # Train sample outcome crosses into Validation!
        else:
            # Embargo at end of train
            if t >= b.train_end - pd.Timedelta(hours=embargo_bars):
                return "purged"
        return "train"
        
    if b.val_start <= t <= b.val_end:
        # Validation split
        if outcome_resolution_time is not None:
            t_res = pd.to_datetime(outcome_resolution_time, utc=True)
            if t_res >= b.holdout_start:
                return "purged"  # Validation sample outcome crosses into Holdout!
        else:
            # Embargo at end of validation
            if t >= b.val_end - pd.Timedelta(hours=embargo_bars):
                return "purged"
        return "val"
        
    if b.holdout_start <= t <= b.holdout_end:
        # Final Holdout split (Test)
        return "holdout"
        
    return "outside"


def add_split_column(
    df: pd.DataFrame,
    decision_col: str = "break_time",
    outcome_col: Optional[str] = "exit_time",
    embargo_bars: int = 24,
) -> pd.DataFrame:
    """Adds a 'split' column to a DataFrame based on decision and outcome timestamps."""
    res_series = df[outcome_col] if (outcome_col and outcome_col in df.columns) else None
    
    splits = []
    for idx, row in df.iterrows():
        dec_t = row[decision_col]
        res_t = row[outcome_col] if res_series is not None else None
        split = assign_sample_split(dec_t, res_t, embargo_bars=embargo_bars)
        splits.append(split)
        
    out = df.copy()
    out["split"] = splits
    return out
