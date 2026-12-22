"""Inference and Decision Policy for Branch A (Detector-Guided CNN).

Scores candidates and applies decision threshold tau (selected strictly on validation).
"""

from __future__ import annotations

from pathlib import Path
from typing import Tuple, Optional
import numpy as np
import torch

from pattcards.cnn.model import BranchA_CNN


def load_branch_a_model(checkpoint_path: Path, device: torch.device = torch.device("cpu")) -> BranchA_CNN:
    """Loads a trained BranchA_CNN model from checkpoint."""
    model = BranchA_CNN()
    chk = torch.load(checkpoint_path, map_location=device)
    state = chk["model_state_dict"] if "model_state_dict" in chk else chk
    model.load_state_dict(state)
    model.to(device)
    model.eval()
    return model


def predict_probabilities(
    model: BranchA_CNN,
    features: np.ndarray,
    batch_size: int = 128,
    device: torch.device = torch.device("cpu"),
) -> np.ndarray:
    """Predicts trade profitability probabilities for candidate windows."""
    model.eval()
    n = len(features)
    if n == 0:
        return np.empty((0,), dtype=np.float32)
        
    probs = []
    with torch.no_grad():
        for i in range(0, n, batch_size):
            bx = torch.from_numpy(features[i : i + batch_size]).float().to(device)
            out = model.predict_proba(bx)
            probs.extend(out.cpu().numpy().flatten())
            
    return np.array(probs, dtype=np.float32)


def select_optimal_threshold(
    val_probs: np.ndarray,
    val_targets: np.ndarray,
    metric: str = "f1",
    candidates: Optional[np.ndarray] = None,
) -> Tuple[float, float]:
    """Selects optimal decision threshold tau strictly on validation set.
    
    Args:
        val_probs: Predicted probabilities on validation set.
        val_targets: Ground-truth binary labels on validation set.
        metric: Criterion ('f1' or 'precision').
        candidates: Candidate thresholds (default: 0.35 to 0.65 in 0.02 steps).
        
    Returns:
        Tuple of (optimal_tau, best_score).
    """
    if candidates is None:
        candidates = np.linspace(0.35, 0.65, 31)
        
    best_tau = 0.5
    best_score = -1.0
    
    for tau in candidates:
        preds = (val_probs >= tau).astype(int)
        tp = np.sum((preds == 1) & (val_targets == 1))
        fp = np.sum((preds == 1) & (val_targets == 0))
        fn = np.sum((preds == 0) & (val_targets == 1))
        
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
        
        score = f1 if metric == "f1" else prec
        if score > best_score:
            best_score = score
            best_tau = float(tau)
            
    return best_tau, best_score
