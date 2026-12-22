"""Alpha-Level Mean–Variance Optimization (MVO) Implementation.

Provides time-aware, long-only, constrained Mean–Variance Optimization across
alpha component strategies.

Mathematical Formulation:
    For alpha strategies 1, ..., N:
    Let r_{i, t} be the portfolio return of alpha i at time t.
    At portfolio formation time T_k, estimate expected returns:
        \\hat{\\mu}_i = (1 / W) \\sum_{t=T_k-W}^{T_k-1} r_{i, t}
    and Ledoit–Wolf shrinkage covariance matrix:
        \\hat{\\Sigma} = (1 - \\delta^*) S + \\delta^* F
    where S is the sample covariance matrix, F = (Tr(S) / N) I is the shrinkage target,
    and \\delta^* \\in [0, 1] is the Ledoit–Wolf (2004) optimal shrinkage intensity.

    Objective:
        max_w  (w^T \\hat{\\mu} - r_f) / sqrt(w^T \\hat{\\Sigma} w)
        subject to:
            \\sum_{i=1}^N w_i = 1
            w_i >= 0  (long-only)
            w_i <= w_max  (concentration cap)

    Combined target portfolio:
        \\tilde{W}(t, s) = \\sum_{i=1}^N a_i(t) w_i(t, s)
        W(t, s) = to_positions(\\tilde{W}(t, s))

Guarantees:
    - Strict Point-in-Time Causality: Only historical returns realized prior to formation
      date T_k enter expected return and covariance estimation.
    - Ledoit-Wolf Shrinkage: Guarantees well-conditioned, positive-definite covariance matrices.
    - Deterministic Fallback: Equal Weight (1/N) is returned whenever optimization fails,
      inputs contain non-finite values, or all excess returns are non-positive.
    - Dynamic Concentration Diagnostics: Tracks effective number of alphas N_eff = 1 / \\sum w_i^2,
      maximum weight, condition numbers, and solver statuses.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from typing import Any, Sequence

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from quantcards.backtest.engine import BacktestConfig, bar_returns_from_close, to_positions
from quantcards.backtest.engine import _pnl_from_weights

logger = logging.getLogger(__name__)

_EPS = 1e-12


@dataclass(frozen=True, slots=True)
class MVOConfig:
    """Configuration parameters for Mean–Variance Optimization.

    Attributes:
        lookback_hours: Historical trailing estimation window in hours (default: 720 = 30 days).
        rebalance_hours: Rebalancing interval in hours (default: 168 = weekly).
        max_weight: Maximum weight cap per alpha (default: 0.25 = 25%).
        risk_free_rate: Risk-free rate per period (default: 0.0).
        cost_bps: Reference round-trip transaction cost in basis points (default: 3.0).
        min_periods: Minimum valid return observations required in lookback window (default: 100).
        eigen_floor: Minimum eigenvalue floor for strict positive definiteness (default: 1e-8).
        maxiter: Maximum solver iterations for SLSQP (default: 500).
        tol: Solver tolerance for termination (default: 1e-6).
    """

    lookback_hours: int = 720
    rebalance_hours: int = 168
    max_weight: float = 0.25
    risk_free_rate: float = 0.0
    cost_bps: float = 3.0
    min_periods: int = 100
    eigen_floor: float = 1e-8
    maxiter: int = 500
    tol: float = 1e-6

    def __post_init__(self) -> None:
        if self.lookback_hours < 2:
            raise ValueError(f"lookback_hours must be >= 2, got {self.lookback_hours}")
        if self.rebalance_hours < 1:
            raise ValueError(f"rebalance_hours must be >= 1, got {self.rebalance_hours}")
        if self.max_weight <= 0.0 or self.max_weight > 1.0:
            raise ValueError(f"max_weight must be in (0.0, 1.0], got {self.max_weight}")
        if self.eigen_floor <= 0.0:
            raise ValueError(f"eigen_floor must be > 0, got {self.eigen_floor}")


@dataclass
class MVODiagnostics:
    """Time-series diagnostics and summary statistics for MVO optimization.

    Attributes:
        effective_alphas: Time series of effective strategy count N_eff,t = 1 / \\sum_i a_{i,t}^2.
        max_alpha_weight: Time series of maximum alpha weight across alphas.
        mean_alpha_weight: Time series of mean alpha weight across eligible alphas.
        alpha_weights: Wide DataFrame (T x N) of time-varying alpha weights.
        rebalance_records: Detailed records for each rebalance date.
        total_rebalances: Total number of rebalance events evaluated.
        failures_count: Total number of solver failures.
        fallback_count: Total number of times deterministic Equal Weight fallback was used.
        mean_neff: Average effective strategy count over time.
        min_neff: Minimum effective strategy count.
        max_neff: Maximum effective strategy count.
        mean_max_weight: Average maximum alpha weight over time.
        max_weight_observed: Absolute maximum alpha weight observed across all alphas and timestamps.
        mean_shrinkage: Average Ledoit–Wolf shrinkage intensity \\delta^*.
        mean_condition_number: Average condition number of the regularized covariance matrix.
        mean_active_alphas: Average number of active alphas with weight > 1e-4.
    """

    effective_alphas: pd.Series
    max_alpha_weight: pd.Series
    mean_alpha_weight: pd.Series
    alpha_weights: pd.DataFrame
    rebalance_records: list[dict[str, Any]] = field(default_factory=list)
    total_rebalances: int = 0
    failures_count: int = 0
    fallback_count: int = 0
    mean_neff: float = float("nan")
    min_neff: float = float("nan")
    max_neff: float = float("nan")
    mean_max_weight: float = float("nan")
    max_weight_observed: float = float("nan")
    mean_shrinkage: float = float("nan")
    mean_condition_number: float = float("nan")
    mean_active_alphas: float = float("nan")

    def to_dict(self) -> dict[str, Any]:
        """Summary dict view for reporting and comparison tables."""
        return {
            "total_rebalances": self.total_rebalances,
            "failures_count": self.failures_count,
            "fallback_count": self.fallback_count,
            "fallback_rate": (
                float(self.fallback_count / self.total_rebalances)
                if self.total_rebalances > 0
                else 0.0
            ),
            "mean_neff": self.mean_neff,
            "min_neff": self.min_neff,
            "max_neff": self.max_neff,
            "mean_max_weight": self.mean_max_weight,
            "max_weight_observed": self.max_weight_observed,
            "mean_shrinkage": self.mean_shrinkage,
            "mean_condition_number": self.mean_condition_number,
            "mean_active_alphas": self.mean_active_alphas,
        }


@dataclass(slots=True)
class MVOResult:
    """Output container for MVO ensemble construction.

    Attributes:
        target_weights: Normalized target portfolio weights (T x S DataFrame, gross=1, dollar-neutral).
        alpha_weights: Time series of alpha weights (T x N DataFrame).
        diagnostics: MVODiagnostics instance with full diagnostic metrics.
    """

    target_weights: pd.DataFrame
    alpha_weights: pd.DataFrame
    diagnostics: MVODiagnostics


def ledoit_wolf_covariance(
    returns: np.ndarray,
    eigen_floor: float = 1e-8,
) -> tuple[np.ndarray, float]:
    """Estimate Ledoit–Wolf shrinkage covariance matrix with numerical safeguards.

    Implements the analytical Ledoit & Wolf (2004) shrinkage formula:
        \\hat{\\Sigma} = (1 - \\delta^*) S + \\delta^* F
    where:
        S = (1 / T) X_c^T X_c  (sample covariance)
        F = (Tr(S) / N) I_N    (spherical shrinkage target)
        \\delta^* = min(b^2, d^2) / d^2  (optimal shrinkage intensity)

    Numerical safeguards:
        - Strict positive definiteness via eigenvalue clipping to eigen_floor.
        - Exact symmetry enforcement: cov = 0.5 * (cov + cov^T).
        - Robust fallback to scaled identity if input is 1D, degenerate, or has <= 1 sample.

    Args:
        returns: 2D array of shape (T, N) representing historical component returns.
        eigen_floor: Minimum eigenvalue threshold for strict positive definiteness.

    Returns:
        Tuple of (shrunk_cov_matrix: np.ndarray of shape (N, N), shrinkage_intensity: float).
    """
    if returns.ndim != 2:
        raise ValueError(f"returns must be a 2D array, got shape {returns.shape}")

    T, N = returns.shape
    if N == 0:
        return np.empty((0, 0), dtype=np.float64), 0.0
    if N == 1:
        var = float(np.var(returns, ddof=1)) if T > 1 else float(np.var(returns))
        return np.array([[max(var, eigen_floor)]], dtype=np.float64), 0.0
    if T < 2:
        # Insufficient observations: fallback to spherical identity
        return np.eye(N, dtype=np.float64) * max(1.0, eigen_floor), 1.0

    # 1. Demean returns
    X_c = returns - np.mean(returns, axis=0, keepdims=True)

    # 2. Sample covariance S (ML estimator 1/T consistent with Ledoit-Wolf 2004)
    S = np.dot(X_c.T, X_c) / float(T)

    # 3. Shrinkage target F = m * I_N, where m = Tr(S) / N
    trace_S = float(np.trace(S))
    m = trace_S / float(N)
    F = m * np.eye(N, dtype=np.float64)

    # 4. Asymptotic quadratic distance d^2 = ||S - F||_F^2
    d2 = float(np.sum((S - F) ** 2))

    if d2 <= _EPS:
        # S is already proportional to identity; zero shrinkage needed
        shrinkage = 0.0
        cov = S
    else:
        # 5. Sum of asymptotic variances b^2_bar:
        # b^2_bar = (1 / T^2) \\sum_{t=1}^T ||x_t x_t^T - S||_F^2
        # Vectorized exact formula: (X_c^2)^T (X_c^2) has entries \\sum_t x_{t,i}^2 x_{t,j}^2
        sum_x2 = np.dot((X_c**2).T, X_c**2)
        b2_bar = float(np.sum(sum_x2 - float(T) * (S**2)) / float(T**2))

        # Clamp b^2 to [0, d^2]
        b2 = max(0.0, min(b2_bar, d2))
        shrinkage = float(b2 / d2)
        shrinkage = max(0.0, min(1.0, shrinkage))

        cov = (1.0 - shrinkage) * S + shrinkage * F

    # 6. Symmetrize and enforce eigenvalue floor
    cov = 0.5 * (cov + cov.T)
    eigvals, eigvecs = np.linalg.eigh(cov)

    if np.any(eigvals < eigen_floor):
        eigvals = np.maximum(eigvals, eigen_floor)
        cov = np.dot(eigvecs * eigvals, eigvecs.T)
        cov = 0.5 * (cov + cov.T)

    return cov, shrinkage


def optimize_mvo_sharpe(
    mu: np.ndarray,
    cov: np.ndarray,
    max_weight: float = 0.25,
    risk_free_rate: float = 0.0,
    maxiter: int = 500,
    tol: float = 1e-6,
) -> tuple[np.ndarray, bool, str]:
    """Solve long-only, constrained Mean–Variance Sharpe ratio optimization.

    Formulation:
        max_w  (w^T (mu - rf)) / sqrt(w^T cov w)
        subject to:
            \\sum_{i=1}^N w_i = 1
            0 <= w_i <= effective_max_weight  for all i

    Safety & Fallback:
        If inputs are non-finite, all excess returns are non-positive,
        covariance is degenerate, or the solver fails to converge,
        a deterministic Equal Weight fallback (w_i = 1/N) is returned.

    Args:
        mu: Expected return vector of shape (N,).
        cov: Covariance matrix of shape (N, N).
        max_weight: Configured maximum weight per alpha strategy.
        risk_free_rate: Risk-free rate per evaluation period.
        maxiter: Maximum SLSQP iterations.
        tol: Solver tolerance.

    Returns:
        Tuple of (
            optimal_weights: np.ndarray of shape (N,),
            success: bool indicating whether optimization succeeded,
            message: str describing solver status or fallback reason,
        ).
    """
    N = len(mu)
    if N == 0:
        return np.empty(0, dtype=np.float64), False, "Empty asset vector"
    if N == 1:
        return np.array([1.0], dtype=np.float64), True, "Single asset"

    # Input validation
    if not np.all(np.isfinite(mu)):
        return np.ones(N, dtype=np.float64) / float(N), False, "Non-finite expected returns"
    if not np.all(np.isfinite(cov)):
        return np.ones(N, dtype=np.float64) / float(N), False, "Non-finite covariance matrix"

    # Feasibility guard: max_weight cannot be less than 1 / N
    effective_max_weight = max(float(max_weight), 1.0 / float(N))

    # Excess expected returns
    excess_mu = mu - risk_free_rate

    # If all excess returns are non-positive, long-only Sharpe ratio is non-positive
    # everywhere, creating numerical pathology. Fallback to Equal Weight.
    if float(np.max(excess_mu)) <= 0.0:
        return (
            np.ones(N, dtype=np.float64) / float(N),
            False,
            "All excess expected returns are non-positive",
        )

    w0 = np.ones(N, dtype=np.float64) / float(N)
    bounds = [(0.0, effective_max_weight) for _ in range(N)]
    cons = (
        {
            "type": "eq",
            "fun": lambda w: np.sum(w) - 1.0,
            "jac": lambda w: np.ones(N, dtype=np.float64),
        },
    )

    def neg_sharpe(w: np.ndarray) -> float:
        port_ret = float(np.dot(w, excess_mu))
        port_var = float(np.dot(w, np.dot(cov, w)))
        port_vol = np.sqrt(max(port_var, _EPS))
        return -port_ret / port_vol

    def grad_neg_sharpe(w: np.ndarray) -> np.ndarray:
        port_ret = float(np.dot(w, excess_mu))
        cov_w = np.dot(cov, w)
        port_var = float(np.dot(w, cov_w))
        port_vol = np.sqrt(max(port_var, _EPS))
        sigma3 = port_vol**3
        return (port_ret * cov_w) / sigma3 - excess_mu / port_vol

    try:
        res = minimize(
            neg_sharpe,
            w0,
            method="SLSQP",
            jac=grad_neg_sharpe,
            bounds=bounds,
            constraints=cons,
            options={"maxiter": maxiter, "ftol": tol},
        )

        # Validate solution integrity
        if (
            res.success
            and np.all(np.isfinite(res.x))
            and np.all(res.x >= -1e-5)
            and np.isclose(np.sum(res.x), 1.0, atol=1e-2)
        ):
            # Cleanly project onto bounds and re-normalize
            w_opt = np.clip(res.x, 0.0, effective_max_weight)
            total_w = float(np.sum(w_opt))
            if total_w > _EPS:
                w_opt = w_opt / total_w
                return w_opt, True, "Optimization converged successfully"

        # Fallback if solver reports failure or constraints violated
        return (
            np.ones(N, dtype=np.float64) / float(N),
            False,
            f"Solver failed or constraints violated: {res.message}",
        )

    except Exception as exc:
        logger.warning("MVO optimization exception: %s", exc)
        return (
            np.ones(N, dtype=np.float64) / float(N),
            False,
            f"Solver exception: {exc}",
        )


def build_mvo_ensemble_weights(
    panels: list[pd.DataFrame],
    alpha_ids: list[str],
    bar_returns: pd.DataFrame,
    config: MVOConfig | None = None,
    eval_start: str | None = None,
    eval_end: str | None = None,
) -> tuple[pd.DataFrame | None, pd.DataFrame, MVODiagnostics | None]:
    """Build time-aware Mean–Variance Optimized ensemble target weights.

    Steps:
        1. Map each alpha panel into dollar-neutral, gross-exposure=1 positions:
           w_{i, t} = to_positions(panel_i).
        2. Compute each alpha strategy's historical gross period return series:
           r_{i, t} = _pnl_from_weights(w_i, bar_returns, lag=1)[0].
        3. At each rebalance date T_k in the evaluation period:
           - Extract trailing historical returns from [T_k - W, T_k - 1].
           - Estimate Ledoit–Wolf shrinkage covariance and sample mean return.
           - Solve constrained Sharpe ratio maximization for alpha weights a(T_k).
           - Hold weights constant until next rebalance T_{k+1}.
        4. Linearly combine component positions:
           \\tilde{W}(t, s) = \\sum_{i=1}^N a_i(t) w_{i, t, s}.
        5. Re-normalize combined target weights via to_positions(\\tilde{W}) to ensure
           exact unit gross exposure and dollar neutrality.
        6. Return normalized weights, alpha allocation weights, and full diagnostics.

    Args:
        panels: List of evaluated alpha panels (timestamps x symbols).
        alpha_ids: List of unique alpha identifiers corresponding to panels.
        bar_returns: Continuous market returns realised during each bar.
        config: MVOConfig parameters.
        eval_start: Test Period evaluation start timestamp string (e.g. "2026-04-01").
        eval_end: Test Period evaluation end timestamp string (e.g. "2026-09-29").

    Returns:
        Tuple of (
            normalized_target_weights: pd.DataFrame (or None if panels empty),
            alpha_weights_df: pd.DataFrame (T x N),
            diagnostics: MVODiagnostics (or None if panels empty),
        ).
    """
    if not panels:
        return None, pd.DataFrame(), None

    if len(panels) != len(alpha_ids):
        raise ValueError(
            f"Mismatch between number of panels ({len(panels)}) and alpha_ids ({len(alpha_ids)})"
        )

    cfg = config or MVOConfig()
    N = len(alpha_ids)

    # 1. Map each alpha panel to dollar-neutral unit-gross target weights
    logger.info("Mapping %d alpha panels to component strategy positions...", N)
    backtest_cfg = BacktestConfig(cost_bps=0.0)
    alpha_positions: dict[str, pd.DataFrame] = {}
    alpha_returns_dict: dict[str, pd.Series] = {}

    for aid, p in zip(alpha_ids, panels):
        pos = to_positions(p)
        alpha_positions[aid] = pos
        # Obtain historical strategy gross return series (lag=1 applied in _pnl_from_weights)
        pnl, _ = _pnl_from_weights(pos, bar_returns, backtest_cfg)
        alpha_returns_dict[aid] = pnl.fillna(0.0)

    # Wide DataFrame of alpha returns: shape (T_total, N)
    alpha_returns_df = pd.DataFrame(alpha_returns_dict)
    ref_pos = next(iter(alpha_positions.values()))
    all_timestamps = ref_pos.index
    symbols = ref_pos.columns

    # Determine Test Period evaluation index
    eval_slice = alpha_returns_df
    if eval_start is not None:
        eval_slice = eval_slice.loc[eval_start:]
    if eval_end is not None:
        eval_slice = eval_slice.loc[:eval_end]

    oos_timestamps = eval_slice.index
    if oos_timestamps.empty:
        raise ValueError("Test Period evaluation index is empty with provided eval_start/eval_end.")

    logger.info(
        "Walk-forward MVO over %d evaluation bars (lookback: %dh, rebalance: %dh, cap: %.2f)...",
        len(oos_timestamps),
        cfg.lookback_hours,
        cfg.rebalance_hours,
        cfg.max_weight,
    )

    alpha_weights_history: list[np.ndarray] = []
    rebalance_records: list[dict[str, Any]] = []
    total_rebalances = 0
    failures_count = 0
    fallback_count = 0

    current_weights = np.ones(N, dtype=np.float64) / float(N)
    last_shrinkage = 0.0
    last_cond = 1.0

    for idx, t in enumerate(oos_timestamps):
        if idx % cfg.rebalance_hours == 0:
            total_rebalances += 1
            t_loc = alpha_returns_df.index.get_loc(t)

            # Strictly historical data prior to formation bar t
            window_start_loc = max(0, t_loc - cfg.lookback_hours)
            hist_returns_df = alpha_returns_df.iloc[window_start_loc:t_loc]

            rec: dict[str, Any] = {
                "timestamp": str(t),
                "rebalance_index": total_rebalances,
                "history_bars": len(hist_returns_df),
                "fallback": False,
            }

            if len(hist_returns_df) >= cfg.min_periods:
                hist_mat = hist_returns_df.to_numpy(dtype=np.float64)
                mu_hat = np.mean(hist_mat, axis=0)

                # Ledoit-Wolf shrinkage covariance estimation
                cov_hat, shrinkage_val = ledoit_wolf_covariance(
                    hist_mat, eigen_floor=cfg.eigen_floor
                )
                last_shrinkage = shrinkage_val
                rec["shrinkage_intensity"] = round(shrinkage_val, 4)

                # Condition number diagnostic
                eigvals = np.linalg.eigvalsh(cov_hat)
                cond_num = (
                    float(np.max(eigvals) / max(np.min(eigvals), 1e-15))
                    if np.min(eigvals) > 0
                    else float("inf")
                )
                last_cond = cond_num
                rec["condition_number"] = round(cond_num, 2)

                # Optimization
                w_opt, success, msg = optimize_mvo_sharpe(
                    mu=mu_hat,
                    cov=cov_hat,
                    max_weight=cfg.max_weight,
                    risk_free_rate=cfg.risk_free_rate,
                    maxiter=cfg.maxiter,
                    tol=cfg.tol,
                )

                rec["solver_success"] = success
                rec["solver_message"] = msg

                if success:
                    current_weights = w_opt
                else:
                    failures_count += 1
                    fallback_count += 1
                    current_weights = w_opt  # optimize_mvo_sharpe returns EW on failure
                    rec["fallback"] = True
            else:
                # Insufficient history before t: Equal Weight fallback
                fallback_count += 1
                current_weights = np.ones(N, dtype=np.float64) / float(N)
                rec["solver_success"] = False
                rec["solver_message"] = f"Insufficient history ({len(hist_returns_df)} < {cfg.min_periods})"
                rec["fallback"] = True
                rec["shrinkage_intensity"] = 1.0
                rec["condition_number"] = 1.0

            # Record rebalance stats
            rec["neff"] = round(float(1.0 / np.sum(current_weights**2)), 2)
            rec["max_weight"] = round(float(np.max(current_weights)), 4)
            rec["active_alphas"] = int(np.sum(current_weights > 1e-4))
            rebalance_records.append(rec)

        alpha_weights_history.append(current_weights)

    # 4. Form alpha weights DataFrame across evaluation period
    alpha_weights_arr = np.array(alpha_weights_history, dtype=np.float64)  # (T_oos, N)
    alpha_weights_df = pd.DataFrame(
        alpha_weights_arr, index=oos_timestamps, columns=alpha_ids
    )

    # Diagnostics time series
    neff_series = pd.Series(
        1.0 / np.sum(alpha_weights_arr**2, axis=1),
        index=oos_timestamps,
        name="effective_alphas",
    )
    max_weight_series = pd.Series(
        np.max(alpha_weights_arr, axis=1),
        index=oos_timestamps,
        name="max_alpha_weight",
    )
    mean_weight_series = pd.Series(
        np.mean(alpha_weights_arr, axis=1),
        index=oos_timestamps,
        name="mean_alpha_weight",
    )

    shrinkages = [r.get("shrinkage_intensity", 0.0) for r in rebalance_records]
    cond_nums = [r.get("condition_number", 1.0) for r in rebalance_records if np.isfinite(r.get("condition_number", 1.0))]
    active_alphas_counts = [r.get("active_alphas", N) for r in rebalance_records]

    diagnostics = MVODiagnostics(
        effective_alphas=neff_series,
        max_alpha_weight=max_weight_series,
        mean_alpha_weight=mean_weight_series,
        alpha_weights=alpha_weights_df,
        rebalance_records=rebalance_records,
        total_rebalances=total_rebalances,
        failures_count=failures_count,
        fallback_count=fallback_count,
        mean_neff=float(np.mean(neff_series)),
        min_neff=float(np.min(neff_series)),
        max_neff=float(np.max(neff_series)),
        mean_max_weight=float(np.mean(max_weight_series)),
        max_weight_observed=float(np.max(max_weight_series)),
        mean_shrinkage=float(np.mean(shrinkages)) if shrinkages else float("nan"),
        mean_condition_number=float(np.mean(cond_nums)) if cond_nums else float("nan"),
        mean_active_alphas=float(np.mean(active_alphas_counts)) if active_alphas_counts else float("nan"),
    )

    # 5. Linearly combine component positions: W_tilde(t, s) = sum_i a_i(t) * w_{i, t, s}
    # Stack alpha positions: shape (N, T_oos, S)
    positions_stack = np.stack(
        [
            alpha_positions[aid]
            .reindex(index=oos_timestamps, columns=symbols)
            .fillna(0.0)
            .to_numpy(dtype=np.float64)
            for aid in alpha_ids
        ],
        axis=0,
    )

    # Matrix multiplication: combined (T_oos, S) = sum_k a[t, k] * w[k, t, s]
    combined_raw = np.einsum("tk,kts->ts", alpha_weights_arr, positions_stack)
    combined_df = pd.DataFrame(combined_raw, index=oos_timestamps, columns=symbols)

    # 6. Re-normalize combined target weights via to_positions()
    target_weights = to_positions(combined_df)

    logger.info(
        "MVO construction complete. Rebalances: %d, Failures: %d, Mean N_eff: %.1f, Max Weight: %.3f",
        total_rebalances,
        failures_count,
        diagnostics.mean_neff,
        diagnostics.max_weight_observed,
    )

    return target_weights, alpha_weights_df, diagnostics
