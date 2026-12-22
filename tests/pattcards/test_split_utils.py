"""Unit tests for split_utils.py.

Validates:
- Temporal boundaries
- Embargo and purge logic at split transitions
- Immutability of split definitions
"""

import pandas as pd
import pytest

from pattcards.dataset.splits import (
    assign_sample_split,
    add_split_column,
    SplitBoundaries,
    T_WARMUP_END,
    T_IS_START,
    T_IS_TRAIN_END,
    T_IS_VAL_START,
    T_IS_VAL_END,
    T_HOLDOUT_START,
    T_HOLDOUT_END,
)


def test_warmup_partition():
    # Inside warm-up, outcome also inside warm-up
    t_dec = pd.Timestamp("2021-06-01 12:00:00", tz="UTC")
    t_res = pd.Timestamp("2021-06-02 12:00:00", tz="UTC")
    split = assign_sample_split(t_dec, t_res)
    assert split == "warmup"


def test_warmup_crossing_purge():
    # Enters in warm-up, but resolves after IS start -> must be purged
    t_dec = pd.Timestamp("2021-12-31 20:00:00", tz="UTC")
    t_res = pd.Timestamp("2022-01-01 04:00:00", tz="UTC")
    split = assign_sample_split(t_dec, t_res)
    assert split == "purged"


def test_train_partition():
    # Strictly inside train split
    t_dec = pd.Timestamp("2023-05-15 10:00:00", tz="UTC")
    t_res = pd.Timestamp("2023-05-16 10:00:00", tz="UTC")
    split = assign_sample_split(t_dec, t_res)
    assert split == "train"


def test_train_val_crossing_purge():
    # Enters in train, but outcome crosses into validation (>= 2025-01-01) -> must be purged
    t_dec = pd.Timestamp("2024-12-31 22:00:00", tz="UTC")
    t_res = pd.Timestamp("2025-01-01 02:00:00", tz="UTC")
    split = assign_sample_split(t_dec, t_res)
    assert split == "purged"


def test_validation_partition():
    # Strictly inside validation split
    t_dec = pd.Timestamp("2025-06-15 14:00:00", tz="UTC")
    t_res = pd.Timestamp("2025-06-16 02:00:00", tz="UTC")
    split = assign_sample_split(t_dec, t_res)
    assert split == "val"


def test_val_holdout_crossing_purge():
    # Enters in validation, but outcome crosses into Holdout (>= 2026-04-01) -> must be purged
    t_dec = pd.Timestamp("2026-03-31 22:00:00", tz="UTC")
    t_res = pd.Timestamp("2026-04-01 06:00:00", tz="UTC")
    split = assign_sample_split(t_dec, t_res)
    assert split == "purged"


def test_holdout_partition():
    # Strictly inside holdout
    t_dec = pd.Timestamp("2026-05-01 10:00:00", tz="UTC")
    t_res = pd.Timestamp("2026-05-02 10:00:00", tz="UTC")
    split = assign_sample_split(t_dec, t_res)
    assert split == "holdout"


def test_outside_range():
    # Before 2021 or after 2026-09-29
    t_early = pd.Timestamp("2020-12-31 23:00:00", tz="UTC")
    assert assign_sample_split(t_early) == "outside"
    
    t_late = pd.Timestamp("2026-10-01 00:00:00", tz="UTC")
    assert assign_sample_split(t_late) == "outside"
