"""PyTorch 1D CNN Architecture for Branch A (Detector-Guided Candidate Quality Scoring).

Evaluates normalized OHLCV candidate windows to predict trade profitability net of 6 bps.
"""

from __future__ import annotations

import torch
import torch.nn as nn


class BranchA_CNN(nn.Module):
    """1D CNN Classifier for evaluating H&S candidate breakout quality."""
    
    def __init__(
        self,
        in_channels: int = 7,
        lookback: int = 64,
        num_filters: int = 32,
        dropout_rate: float = 0.25,
    ):
        super().__init__()
        self.in_channels = in_channels
        self.lookback = lookback
        
        # Block 1: Local pattern extraction (kernel 5)
        self.block1 = nn.Sequential(
            nn.Conv1d(in_channels, num_filters, kernel_size=5, padding=2, bias=False),
            nn.BatchNorm1d(num_filters),
            nn.LeakyReLU(0.1, inplace=True),
            nn.Dropout(dropout_rate),
        )
        
        # Block 2: Structural feature pooling (kernel 5, stride 2 pooling)
        self.block2 = nn.Sequential(
            nn.Conv1d(num_filters, num_filters * 2, kernel_size=5, padding=2, bias=False),
            nn.BatchNorm1d(num_filters * 2),
            nn.LeakyReLU(0.1, inplace=True),
            nn.MaxPool1d(kernel_size=2, stride=2),
            nn.Dropout(dropout_rate),
        )
        
        # Block 3: High-level geometry aggregation (kernel 3)
        self.block3 = nn.Sequential(
            nn.Conv1d(num_filters * 2, num_filters * 4, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm1d(num_filters * 4),
            nn.LeakyReLU(0.1, inplace=True),
            nn.AdaptiveAvgPool1d(1),
        )
        
        # Classification Head
        self.fc = nn.Sequential(
            nn.Linear(num_filters * 4, 32),
            nn.LeakyReLU(0.1, inplace=True),
            nn.Dropout(dropout_rate),
            nn.Linear(32, 1),
        )
        
        self._initialize_weights()
        
    def _initialize_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Conv1d):
                nn.init.kaiming_normal_(m.weight, mode="fan_out", nonlinearity="leaky_relu")
            elif isinstance(m, nn.BatchNorm1d):
                nn.init.constant_(m.weight, 1.0)
                nn.init.constant_(m.bias, 0.0)
            elif isinstance(m, nn.Linear):
                nn.init.xavier_normal_(m.weight)
                nn.init.constant_(m.bias, 0.0)
                
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass.
        
        Args:
            x: Input tensor of shape (batch_size, in_channels, lookback).
            
        Returns:
            Logits tensor of shape (batch_size, 1).
        """
        out = self.block1(x)
        out = self.block2(out)
        out = self.block3(out)
        out = out.squeeze(-1)
        logits = self.fc(out)
        return logits
        
    def predict_proba(self, x: torch.Tensor) -> torch.Tensor:
        """Computes sigmoid probabilities in [0, 1] under evaluation mode."""
        was_training = self.training
        self.eval()
        with torch.no_grad():
            logits = self.forward(x)
            probs = torch.sigmoid(logits)
        if was_training:
            self.train()
        return probs

