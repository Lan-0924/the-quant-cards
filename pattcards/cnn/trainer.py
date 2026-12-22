"""Controlled Retraining Engine for Branch A v2 (Detector-Guided CNN).

Enforces:
- Deterministic seeding (seed 42).
- Ranking-aware checkpoint selection (Validation PR-AUC and ROC-AUC).
- Mode collapse guard: min_score_std >= 0.015.
- Directional ranking guard: score_separation (winner_mean - loser_mean) > 0.
- Strict early stopping policy with configurable patience.
- Complete per-epoch metric history logging.
- Fallback checkpoint persistence with explicit qualification flags.
"""

from __future__ import annotations

import copy
import random
from pathlib import Path
from typing import Dict, Any, Optional
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import (
    roc_auc_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
)

from pattcards.cnn.model import BranchA_CNN


def set_seed(seed: int = 42) -> None:
    """Sets deterministic seeds across python, numpy, and torch."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.use_deterministic_algorithms(False)


class BranchAv2Trainer:
    """Retraining engine for Branch A v2 with ranking-aware checkpoint selection."""
    
    def __init__(
        self,
        model: BranchA_CNN,
        device: torch.device = torch.device("cpu"),
        learning_rate: float = 1e-4,
        weight_decay: float = 1e-4,
        pos_weight: Optional[float] = None,
    ):
        self.model = model.to(device)
        self.device = device
        
        pos_weight_t = torch.tensor([pos_weight], device=device) if pos_weight else None
        self.criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight_t)
        self.optimizer = torch.optim.AdamW(
            self.model.parameters(),
            lr=learning_rate,
            weight_decay=weight_decay,
        )
        self.learning_rate = learning_rate
        self.weight_decay = weight_decay
        self.pos_weight = pos_weight

    def fit(
        self,
        train_x: np.ndarray,
        train_y: np.ndarray,
        val_x: np.ndarray,
        val_y: np.ndarray,
        epochs: int = 40,
        batch_size: int = 64,
        patience: int = 15,
        min_score_std: float = 0.015,
        save_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Trains BranchA_CNN with validation tracking and ranking-aware early stopping."""
        train_dataset = TensorDataset(
            torch.from_numpy(train_x).float(),
            torch.from_numpy(train_y).float().unsqueeze(1),
        )
        val_dataset = TensorDataset(
            torch.from_numpy(val_x).float(),
            torch.from_numpy(val_y).float().unsqueeze(1),
        )
        
        g = torch.Generator()
        g.manual_seed(42)
        train_loader = DataLoader(
            train_dataset,
            batch_size=batch_size,
            shuffle=True,
            generator=g,
        )
        val_loader = DataLoader(val_dataset, batch_size=batch_size, shuffle=False)
        
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(self.optimizer, T_max=epochs)
        
        history = {
            "epoch": [],
            "train_loss": [],
            "val_loss": [],
            "val_roc_auc": [],
            "val_pr_auc": [],
            "val_accuracy": [],
            "val_brier_score": [],
            "val_prob_mean": [],
            "val_prob_std": [],
            "val_prob_min": [],
            "val_prob_max": [],
            "winner_score_mean": [],
            "loser_score_mean": [],
            "score_separation": [],
            "val_tp": [],
            "val_fp": [],
            "val_tn": [],
            "val_fn": [],
            "checkpoint_saved": [],
        }
        
        best_val_pr_auc = -1.0
        best_epoch = -1
        best_val_loss = float("inf")
        best_val_roc_auc = 0.0
        best_separation = 0.0
        best_std = 0.0
        best_mean = 0.0
        best_win_mean = 0.0
        best_loss_mean = 0.0
        best_brier = 0.0
        best_state_dict = None
        
        # Track epoch with highest ROC-AUC as fallback
        fallback_epoch = -1
        fallback_roc_auc = -1.0
        fallback_state_dict = None
        fallback_metrics = {}
        
        patience_counter = 0
        early_stopped = False
        
        for epoch in range(1, epochs + 1):
            self.model.train()
            train_losses = []
            
            for bx, by in train_loader:
                bx, by = bx.to(self.device), by.to(self.device)
                self.optimizer.zero_grad()
                out = self.model(bx)
                loss = self.criterion(out, by)
                loss.backward()
                nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=2.0)
                self.optimizer.step()
                train_losses.append(loss.item())
                
            scheduler.step()
            mean_train_loss = float(np.mean(train_losses))
            
            # Validation pass
            self.model.eval()
            val_losses = []
            val_preds = []
            val_targets = []
            
            with torch.no_grad():
                for bx, by in val_loader:
                    bx, by = bx.to(self.device), by.to(self.device)
                    out = self.model(bx)
                    loss = self.criterion(out, by)
                    val_losses.append(loss.item())
                    probs = torch.sigmoid(out).cpu().numpy().flatten()
                    val_preds.extend(probs)
                    val_targets.extend(by.cpu().numpy().flatten())
                    
            mean_val_loss = float(np.mean(val_losses))
            val_preds_arr = np.array(val_preds, dtype=np.float32)
            val_targets_arr = np.array(val_targets, dtype=int)
            
            # Classification and Ranking Metrics
            try:
                val_roc_auc = float(roc_auc_score(val_targets_arr, val_preds_arr))
                val_pr_auc = float(average_precision_score(val_targets_arr, val_preds_arr))
            except Exception:
                val_roc_auc = 0.5
                val_pr_auc = float(val_targets_arr.mean())
                
            val_acc = float(((val_preds_arr >= 0.5) == val_targets_arr).mean())
            val_brier = float(brier_score_loss(val_targets_arr, val_preds_arr))
            
            # Distribution Diagnostics
            p_mean = float(np.mean(val_preds_arr))
            p_std = float(np.std(val_preds_arr))
            p_min = float(np.min(val_preds_arr))
            p_max = float(np.max(val_preds_arr))
            
            # Score Separation (Winners vs Losers)
            winners = val_preds_arr[val_targets_arr == 1]
            losers = val_preds_arr[val_targets_arr == 0]
            win_mean = float(np.mean(winners)) if len(winners) > 0 else 0.0
            loss_mean = float(np.mean(losers)) if len(losers) > 0 else 0.0
            separation = float(win_mean - loss_mean)
            
            # Confusion matrix at 0.5
            cm = confusion_matrix(val_targets_arr, (val_preds_arr >= 0.5).astype(int), labels=[0, 1])
            tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])
            
            # Track fallback state (highest ROC-AUC)
            if val_roc_auc > fallback_roc_auc:
                fallback_roc_auc = val_roc_auc
                fallback_epoch = epoch
                fallback_state_dict = copy.deepcopy(self.model.state_dict())
                fallback_metrics = {
                    "val_loss": mean_val_loss,
                    "val_roc_auc": val_roc_auc,
                    "val_pr_auc": val_pr_auc,
                    "score_mean": p_mean,
                    "score_std": p_std,
                    "winner_score_mean": win_mean,
                    "loser_score_mean": loss_mean,
                    "score_separation": separation,
                    "brier_score": val_brier,
                }
                
            # Checkpoint Eligibility Guardrails:
            # 1. Non-trivial score variance (std >= min_score_std)
            # 2. Positive separation (separation > 0.0)
            is_eligible = (p_std >= min_score_std) and (separation > 0.0)
            checkpoint_saved = False
            
            if is_eligible and val_pr_auc > best_val_pr_auc:
                best_val_pr_auc = val_pr_auc
                best_epoch = epoch
                best_val_loss = mean_val_loss
                best_val_roc_auc = val_roc_auc
                best_separation = separation
                best_std = p_std
                best_mean = p_mean
                best_win_mean = win_mean
                best_loss_mean = loss_mean
                best_brier = val_brier
                best_state_dict = copy.deepcopy(self.model.state_dict())
                checkpoint_saved = True
                patience_counter = 0
                
                if save_path:
                    save_path.parent.mkdir(parents=True, exist_ok=True)
                    torch.save({
                        "epoch": epoch,
                        "model_state_dict": best_state_dict,
                        "optimizer_state_dict": self.optimizer.state_dict(),
                        "val_loss": mean_val_loss,
                        "val_roc_auc": val_roc_auc,
                        "val_pr_auc": val_pr_auc,
                        "score_mean": p_mean,
                        "score_std": p_std,
                        "winner_score_mean": win_mean,
                        "loser_score_mean": loss_mean,
                        "score_separation": separation,
                        "brier_score": val_brier,
                        "learning_rate": self.learning_rate,
                        "passed_guardrails": True,
                    }, save_path)
            else:
                patience_counter += 1
                
            # Log history
            history["epoch"].append(epoch)
            history["train_loss"].append(mean_train_loss)
            history["val_loss"].append(mean_val_loss)
            history["val_roc_auc"].append(val_roc_auc)
            history["val_pr_auc"].append(val_pr_auc)
            history["val_accuracy"].append(val_acc)
            history["val_brier_score"].append(val_brier)
            history["val_prob_mean"].append(p_mean)
            history["val_prob_std"].append(p_std)
            history["val_prob_min"].append(p_min)
            history["val_prob_max"].append(p_max)
            history["winner_score_mean"].append(win_mean)
            history["loser_score_mean"].append(loss_mean)
            history["score_separation"].append(separation)
            history["val_tp"].append(tp)
            history["val_fp"].append(fp)
            history["val_tn"].append(tn)
            history["val_fn"].append(fn)
            history["checkpoint_saved"].append(checkpoint_saved)
            
            # Early stopping check
            if patience_counter >= patience:
                early_stopped = True
                break
                
        # Handle fallback if no checkpoint met the strict guardrails
        passed_guardrails = True
        if best_epoch == -1:
            passed_guardrails = False
            best_epoch = fallback_epoch
            best_val_loss = fallback_metrics["val_loss"]
            best_val_pr_auc = fallback_metrics["val_pr_auc"]
            best_val_roc_auc = fallback_metrics["val_roc_auc"]
            best_separation = fallback_metrics["score_separation"]
            best_std = fallback_metrics["score_std"]
            best_mean = fallback_metrics["score_mean"]
            best_win_mean = fallback_metrics["winner_score_mean"]
            best_loss_mean = fallback_metrics["loser_score_mean"]
            best_brier = fallback_metrics["brier_score"]
            best_state_dict = fallback_state_dict
            
            if save_path and best_state_dict is not None:
                save_path.parent.mkdir(parents=True, exist_ok=True)
                torch.save({
                    "epoch": best_epoch,
                    "model_state_dict": best_state_dict,
                    "optimizer_state_dict": self.optimizer.state_dict(),
                    "val_loss": best_val_loss,
                    "val_roc_auc": best_val_roc_auc,
                    "val_pr_auc": best_val_pr_auc,
                    "score_mean": best_mean,
                    "score_std": best_std,
                    "winner_score_mean": best_win_mean,
                    "loser_score_mean": best_loss_mean,
                    "score_separation": best_separation,
                    "brier_score": best_brier,
                    "learning_rate": self.learning_rate,
                    "passed_guardrails": False,
                }, save_path)
                
        return {
            "history": history,
            "best_epoch": best_epoch,
            "best_val_loss": best_val_loss,
            "best_val_pr_auc": best_val_pr_auc,
            "best_val_roc_auc": best_val_roc_auc,
            "best_separation": best_separation,
            "best_std": best_std,
            "best_mean": best_mean,
            "passed_guardrails": passed_guardrails,
            "early_stopped": early_stopped,
            "total_epochs_trained": len(history["epoch"]),
        }
