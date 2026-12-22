"""Standardized Evaluation and Performance Metrics.

Provides:
1. Trade-level metrics (win rate, profit factor, net return, duration, exit distribution).
2. Portfolio-level metrics (Sharpe, CAGR, volatility, max drawdown, exposure, turnover)
   with canonical QuantCard 6 bps costs and D-02 intrabar fill reconciliation.
3. ML classification metrics (accuracy, precision, recall, F1, ROC-AUC).
"""

from __future__ import annotations

from typing import Dict, Any, Optional
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
)

PERIODS_PER_YEAR_1H = 8760.0


def compute_trade_metrics(trades_df: pd.DataFrame, cost_bps: float = 6.0) -> Dict[str, Any]:
    """Computes comprehensive trade-level performance metrics."""
    if trades_df.empty:
        return {
            "trades": 0,
            "win_rate_6bps": 0.0,
            "profit_factor_6bps": 0.0,
            "mean_net_ret_bps": 0.0,
            "total_ret": 0.0,
        }
        
    n_trades = len(trades_df)
    n_long = int((trades_df["pattern_type"] == "IHS").sum()) if "pattern_type" in trades_df.columns else 0
    n_short = int((trades_df["pattern_type"] == "HS").sum()) if "pattern_type" in trades_df.columns else 0
    
    cost_dec = cost_bps / 10000.0
    if cost_bps == 6.0 and "net_return_6bps" in trades_df.columns:
        net_rets = trades_df["net_return_6bps"]
    elif "gross_return" in trades_df.columns:
        net_rets = trades_df["gross_return"] - cost_dec
    elif "net_return_6bps" in trades_df.columns:
        # Reconstruct from net_return_6bps if gross_return missing
        net_rets = trades_df["net_return_6bps"] + 0.0006 - cost_dec
    else:
        net_rets = pd.Series(0.0, index=trades_df.index)
        
    is_win = net_rets > 0.0
    win_rate = float(is_win.mean())
    
    pos_pnl = float(net_rets[net_rets > 0].sum())
    neg_pnl = float(abs(net_rets[net_rets < 0].sum()))
    pf = float(pos_pnl / neg_pnl) if neg_pnl > 1e-12 else (np.inf if pos_pnl > 0 else 0.0)
    
    mean_ret_bps = float(net_rets.mean() * 10000.0)
    total_ret = float(net_rets.sum())
    avg_duration = float(trades_df["duration_bars"].mean()) if "duration_bars" in trades_df.columns else 0.0
    
    exit_counts = trades_df["exit_reason"].value_counts().to_dict() if "exit_reason" in trades_df.columns else {}
    tp_pct = float(exit_counts.get("take_profit", 0) / n_trades * 100.0)
    sl_pct = float(exit_counts.get("stop_loss", 0) / n_trades * 100.0)
    to_pct = float(exit_counts.get("timeout", 0) / n_trades * 100.0)
    
    return {
        "trades": n_trades,
        "long_trades": n_long,
        "short_trades": n_short,
        "win_rate_6bps": win_rate,
        "profit_factor_6bps": pf,
        "mean_net_ret_bps": mean_ret_bps,
        "total_trade_return": total_ret,
        "avg_duration_bars": avg_duration,
        "tp_pct": tp_pct,
        "sl_pct": sl_pct,
        "timeout_pct": to_pct,
    }


def compute_portfolio_backtest(
    trades_df: pd.DataFrame,
    close_mat: pd.DataFrame,
    cost_bps: float = 6.0,
    reconcile_d02: bool = True,
    open_mat: Optional[pd.DataFrame] = None,
    borrow_apr: float = 0.0,
) -> Dict[str, Any]:
    """Computes reconciled portfolio equity curve and performance metrics under Variant (b) open execution."""
    if trades_df.empty or close_mat.empty:
        return {
            "sharpe": 0.0,
            "cagr": 0.0,
            "volatility": 0.0,
            "max_pct_dd": 0.0,
            "total_return": 0.0,
        }
        
    idx = close_mat.index
    symbols = [s for s in trades_df["symbol"].unique() if s in close_mat.columns]
    if not symbols:
        return {
            "sharpe": 0.0,
            "cagr": 0.0,
            "volatility": 0.0,
            "max_pct_dd": 0.0,
            "total_return": 0.0,
        }
    
    if open_mat is None:
        try:
            from pattcards.market_data import MarketDataLoader
            loader = MarketDataLoader()
            full_o, _, _, _, _ = loader.load_ohlcv()
            open_mat = full_o.loc[idx[0]:idx[-1]]
        except Exception:
            open_mat = None

    raw_w = pd.DataFrame(0.0, index=idx, columns=symbols)
    asset_rets = close_mat[symbols].pct_change(fill_method=None).fillna(0.0).copy()
    
    for _, tr in trades_df.iterrows():
        sym = tr["symbol"]
        if sym not in raw_w.columns:
            continue
        e_t = tr["entry_time"]
        x_t = tr["exit_time"]
        dir_val = 1.0 if tr.get("pattern_type") == "IHS" else -1.0
        
        try:
            raw_w.loc[e_t:x_t, sym] = dir_val
            e_loc = idx.get_loc(e_t)
            x_loc = idx.get_loc(x_t)
            sym_col = asset_rets.columns.get_loc(sym)
            
            # Entry price: open(e_t) under Variant (b)
            if open_mat is not None and sym in open_mat.columns:
                o_entry = open_mat.iloc[e_loc][sym]
            elif e_loc > 0:
                o_entry = close_mat.iloc[e_loc - 1][sym]
            else:
                o_entry = close_mat.iloc[e_loc][sym]
                
            exit_p = tr["exit_price"] if "exit_price" in tr else close_mat.iloc[x_loc][sym]
            
            if reconcile_d02:
                if e_loc == x_loc:
                    if o_entry > 0:
                        asset_rets.iloc[e_loc, sym_col] = (exit_p - o_entry) / o_entry
                else:
                    if o_entry > 0:
                        c_entry = close_mat.iloc[e_loc][sym]
                        asset_rets.iloc[e_loc, sym_col] = (c_entry - o_entry) / o_entry
                    if x_loc > 0:
                        prev_close = close_mat.iloc[x_loc - 1][sym]
                        if prev_close > 0:
                            asset_rets.iloc[x_loc, sym_col] = (exit_p - prev_close) / prev_close
        except Exception:
            pass
            
    gross_w = raw_w.abs().sum(axis=1)
    target_w = raw_w.div(gross_w.where(gross_w > 1e-12), axis=0).fillna(0.0)
    # Under Variant (b), positions are active starting directly at entry bar open
    held = target_w.copy()
    
    turnover = (target_w - target_w.shift(1).fillna(0.0)).abs().sum(axis=1)
    fee = turnover * (cost_bps / 20000.0)
    
    if borrow_apr > 0.0:
        # Financing cost on short positions
        short_w = target_w.clip(upper=0.0).abs().sum(axis=1)
        financing_fee = short_w * (borrow_apr / PERIODS_PER_YEAR_1H)
        fee = fee + financing_fee
        
    pos_pnl = (held * asset_rets).sum(axis=1)
    net_pnl = (pos_pnl - fee).dropna()
    
    if len(net_pnl) < 2 or net_pnl.std() < 1e-12:
        return {
            "sharpe": 0.0,
            "cagr": 0.0,
            "volatility": 0.0,
            "max_pct_dd": 0.0,
            "total_return": float(net_pnl.sum()),
        }
        
    # Annualized metrics
    mean_ret = float(net_pnl.mean())
    vol = float(net_pnl.std() * np.sqrt(PERIODS_PER_YEAR_1H))
    sharpe = float((mean_ret * np.sqrt(PERIODS_PER_YEAR_1H)) / (net_pnl.std() + 1e-12))
    
    # Compounded equity curve
    eq = (1.0 + net_pnl).cumprod()
    peak = eq.cummax()
    dd = (peak - eq) / peak.where(peak > 1e-12)
    max_pct_dd = float(dd.max())
    
    tot_ret = float(eq.iloc[-1] - 1.0)
    n_years = len(net_pnl) / PERIODS_PER_YEAR_1H
    cagr = float((eq.iloc[-1] ** (1.0 / max(n_years, 0.01))) - 1.0) if eq.iloc[-1] > 0 else -1.0
    
    return {
        "sharpe": sharpe,
        "cagr": cagr,
        "volatility": vol,
        "max_pct_dd": max_pct_dd,
        "total_return": tot_ret,
        "mean_turnover": float(turnover.mean()),
        "mean_exposure": float(held.abs().sum(axis=1).mean()),
    }
        
    # Annualized metrics
    mean_ret = float(net_pnl.mean())
    vol = float(net_pnl.std() * np.sqrt(PERIODS_PER_YEAR_1H))
    sharpe = float((mean_ret * np.sqrt(PERIODS_PER_YEAR_1H)) / (net_pnl.std() + 1e-12))
    
    # Compounded equity curve
    eq = (1.0 + net_pnl).cumprod()
    peak = eq.cummax()
    dd = (peak - eq) / peak.where(peak > 1e-12)
    max_pct_dd = float(dd.max())
    
    tot_ret = float(eq.iloc[-1] - 1.0)
    n_years = len(net_pnl) / PERIODS_PER_YEAR_1H
    cagr = float((eq.iloc[-1] ** (1.0 / max(n_years, 0.01))) - 1.0) if eq.iloc[-1] > 0 else -1.0
    
    return {
        "sharpe": sharpe,
        "cagr": cagr,
        "volatility": vol,
        "max_pct_dd": max_pct_dd,
        "total_return": tot_ret,
        "mean_turnover": float(turnover.mean()),
        "mean_exposure": float(held.abs().sum(axis=1).mean()),
    }


def compute_ml_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> Dict[str, float]:
    """Computes binary classification evaluation metrics."""
    y_true = np.asarray(y_true, dtype=int)
    y_prob = np.asarray(y_prob, dtype=float)
    y_pred = (y_prob >= threshold).astype(int)
    
    acc = float(accuracy_score(y_true, y_pred))
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    
    try:
        roc_auc = float(roc_auc_score(y_true, y_prob)) if len(np.unique(y_true)) > 1 else 0.5
    except Exception:
        roc_auc = 0.5
        
    return {
        "accuracy": acc,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "roc_auc": roc_auc,
    }
