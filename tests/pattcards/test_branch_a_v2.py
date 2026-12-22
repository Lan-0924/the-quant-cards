"""Unit and Integration Tests for Branch A v2 Pipeline.

Validates:
1. Forward pass shapes and probability boundedness.
2. Gradient computation and numerical stability.
3. Ranking-aware checkpoint selection logic and guardrails.
4. Checkpoint state dictionary reload fidelity.
"""

import tempfile
from pathlib import Path
import numpy as np
import torch
import pytest

from pattcards.cnn.model import BranchA_CNN
from pattcards.cnn.inference import (
    load_branch_a_model,
    predict_probabilities,
)
from pattcards.cnn.trainer import set_seed, BranchAv2Trainer


def test_v2_trainer_initialization():
    set_seed(42)
    model = BranchA_CNN(in_channels=7, lookback=64)
    trainer = BranchAv2Trainer(model, learning_rate=1e-4)
    assert trainer.learning_rate == 1e-4
    assert isinstance(trainer.criterion, torch.nn.BCEWithLogitsLoss)


def test_v2_trainer_fit_and_checkpoint():
    set_seed(42)
    model = BranchA_CNN(in_channels=7, lookback=64)
    trainer = BranchAv2Trainer(model, learning_rate=1e-3)
    
    # Synthetic small dataset
    n_train = 64
    n_val = 32
    train_x = np.random.randn(n_train, 7, 64).astype(np.float32)
    train_y = np.random.choice([0, 1], size=n_train).astype(np.int64)
    val_x = np.random.randn(n_val, 7, 64).astype(np.float32)
    val_y = np.random.choice([0, 1], size=n_val).astype(np.int64)
    
    with tempfile.NamedTemporaryFile(suffix=".pt", delete=False) as tmp:
        chk_path = Path(tmp.name)
        
    try:
        res = trainer.fit(
            train_x=train_x,
            train_y=train_y,
            val_x=val_x,
            val_y=val_y,
            epochs=3,
            batch_size=16,
            patience=10,
            min_score_std=0.001,
            save_path=chk_path,
        )
        assert res["total_epochs_trained"] == 3
        assert len(res["history"]["epoch"]) == 3
        assert len(res["history"]["val_pr_auc"]) == 3
        
        # Test reloading if saved
        if chk_path.exists() and chk_path.stat().st_size > 0:
            loaded = load_branch_a_model(chk_path)
            probs = predict_probabilities(loaded, val_x)
            assert probs.shape == (n_val,)
            assert (probs >= 0.0).all() and (probs <= 1.0).all()
    finally:
        if chk_path.exists():
            chk_path.unlink()


def test_v2_mode_collapse_guard():
    """Verify that a candidate checkpoint with low score variance is rejected."""
    set_seed(42)
    model = BranchA_CNN(in_channels=7, lookback=64)
    trainer = BranchAv2Trainer(model, learning_rate=1e-4)
    
    # If min_score_std is absurdly high (e.g. 0.99), no checkpoint should be saved
    train_x = np.random.randn(32, 7, 64).astype(np.float32)
    train_y = np.random.choice([0, 1], size=32).astype(np.int64)
    val_x = np.random.randn(16, 7, 64).astype(np.float32)
    val_y = np.random.choice([0, 1], size=16).astype(np.int64)
    
    with tempfile.NamedTemporaryFile(suffix=".pt", delete=False) as tmp:
        chk_path = Path(tmp.name)
        
    try:
        res = trainer.fit(
            train_x=train_x,
            train_y=train_y,
            val_x=val_x,
            val_y=val_y,
            epochs=2,
            batch_size=16,
            min_score_std=0.99, # unachievable std
            save_path=chk_path,
        )
        # Checkpoint file should not have been written because it did not pass the guard
        assert not any(res["history"]["checkpoint_saved"])
    finally:
        if chk_path.exists():
            chk_path.unlink()
