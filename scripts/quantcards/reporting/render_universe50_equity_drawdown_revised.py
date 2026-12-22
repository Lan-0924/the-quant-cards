"""Re-render the Universe50 equity/drawdown figure from stored returns.

This script does not rerun any backtest or alter portfolio weights. It reads the
existing ``portfolio_returns.csv`` and ``metrics_comparison.csv``, reconstructs
the same arithmetic equity and peak-to-trough drawdown series used by the
experiment, validates them against the stored metrics, and writes a revised PNG.
The original figure is produced by ``scripts/quantcards/evaluate_mvo.py``; that script is
left unchanged so other universe figures are not affected.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator
import numpy as np
import pandas as pd

import sys

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import MVO_6BPS_DIR  # noqa: E402

import shared.evaluation.metrics as qm  # noqa: E402  metrics audit: central definitions

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_EXPERIMENT_DIR = (
    MVO_6BPS_DIR / "Universe50"
)

_EW_COLOR = "#0072B2"
_MVO_COLOR = "#D55E00"
_DASH = (0, (4.0, 2.0))

_SERIES = (
    ("Pool", "Equal Weight", 0.0),
    ("Pool", "MVO", 0.0),
    ("Pool", "Equal Weight", 6.0),
    ("Pool", "MVO", 6.0),
    ("Qual", "Equal Weight", 0.0),
    ("Qual", "MVO", 0.0),
    ("Qual", "Equal Weight", 6.0),
    ("Qual", "MVO", 6.0),
)

_ALPHA_SET_NAMES = {
    "Pool": "Alpha Pool",
    "Qual": "Qualified Alphas",
}


def _series_label(alpha_set: str, method: str, cost_bps: float) -> str:
    return f"{alpha_set} — {method} ({cost_bps:.1f} bps)"


def _style(method: str, cost_bps: float) -> tuple[str, tuple[float, tuple[float, float]] | str]:
    color = _EW_COLOR if method == "Equal Weight" else _MVO_COLOR
    linestyle = "-" if cost_bps == 0.0 else _DASH
    return color, linestyle


def load_and_validate(
    experiment_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    returns_path = experiment_dir / "portfolio_returns.csv"
    metrics_path = experiment_dir / "metrics_comparison.csv"
    if not returns_path.exists():
        raise FileNotFoundError(returns_path)
    if not metrics_path.exists():
        raise FileNotFoundError(metrics_path)

    returns = pd.read_csv(returns_path, index_col=0, parse_dates=True).sort_index()
    metrics = qm.normalize_metric_columns(pd.read_csv(metrics_path))

    if not returns.index.is_monotonic_increasing:
        raise ValueError("portfolio_returns.csv index is not monotonically increasing")
    if returns.columns.has_duplicates:
        raise ValueError("portfolio_returns.csv has duplicate series names")

    expected_columns = [_series_label(*spec) for spec in _SERIES]
    missing = [col for col in expected_columns if col not in returns.columns]
    if missing:
        raise KeyError(f"Missing expected return series: {missing}")

    equity = 1.0 + returns[expected_columns].fillna(0.0).cumsum()
    drawdown = equity.apply(qm.drawdown_from_equity)

    tolerance = 1e-4
    for alpha_set, method, cost_bps in _SERIES:
        label = _series_label(alpha_set, method, cost_bps)
        row = metrics[
            (metrics["Alpha Set"] == _ALPHA_SET_NAMES[alpha_set])
            & (metrics["Method"] == method)
            & np.isclose(metrics["Cost (bps)"], cost_bps)
        ]
        if len(row) != 1:
            raise ValueError(
                f"Expected exactly one metrics row for {label}, found {len(row)}"
            )
        row = row.iloc[0]

        final_excess_return = float(equity[label].iloc[-1] - 1.0)
        stored_return = float(row["Net Return"])
        if abs(final_excess_return - stored_return) > tolerance:
            raise AssertionError(
                f"{label}: reconstructed final return {final_excess_return:.6f} "
                f"!= stored Net Return {stored_return:.6f}"
            )

        maxdd = float(-drawdown[label].min())
        stored_maxdd = float(row["MaxDD"])
        if abs(maxdd - stored_maxdd) > tolerance:
            raise AssertionError(
                f"{label}: reconstructed MaxDD {maxdd:.6f} "
                f"!= stored MaxDD {stored_maxdd:.6f}"
            )

        console_label = label.replace("—", "-")
        print(
            f"OK {console_label}: "
            f"E_T-1={final_excess_return:.6f} (stored {stored_return:.4f}); "
            f"MaxDD={maxdd:.6f} (stored {stored_maxdd:.4f})"
        )

    universe = str(metrics["Universe"].iloc[0])
    pool_count = int(
        metrics[
            (metrics["Alpha Set"] == "Alpha Pool")
            & (metrics["Method"] == "Equal Weight")
            & np.isclose(metrics["Cost (bps)"], 0.0)
        ]["Alpha Count"].iloc[0]
    )
    qual_count = int(
        metrics[
            (metrics["Alpha Set"] == "Qualified Alphas")
            & (metrics["Method"] == "Equal Weight")
            & np.isclose(metrics["Cost (bps)"], 0.0)
        ]["Alpha Count"].iloc[0]
    )

    return returns, metrics, equity, drawdown, universe, pool_count, qual_count


def render(
    returns: pd.DataFrame,
    equity: pd.DataFrame,
    drawdown: pd.DataFrame,
    universe: str,
    pool_count: int,
    qual_count: int,
    output_path: Path,
) -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9.0,
            "axes.titlesize": 10.5,
            "axes.labelsize": 9.2,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 8.8,
            "axes.linewidth": 0.8,
            "axes.edgecolor": "#444444",
            "axes.labelcolor": "#222222",
            "xtick.color": "#444444",
            "ytick.color": "#444444",
            "text.color": "#222222",
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "mathtext.fontset": "dejavusans",
        }
    )

    fig, axes = plt.subplots(
        2,
        2,
        figsize=(10.2, 7.8),
        sharex="col",
        sharey="row",
        gridspec_kw={"height_ratios": [1.35, 1.0]},
    )
    ax_eq_pool, ax_eq_qual = axes[0]
    ax_dd_pool, ax_dd_qual = axes[1]

    equity_panels = (
        (ax_eq_pool, "Pool"),
        (ax_eq_qual, "Qual"),
    )
    drawdown_panels = (
        (ax_dd_pool, "Pool"),
        (ax_dd_qual, "Qual"),
    )

    for ax, alpha_set in equity_panels:
        for method, cost_bps in (
            ("Equal Weight", 0.0),
            ("MVO", 0.0),
            ("Equal Weight", 6.0),
            ("MVO", 6.0),
        ):
            label = _series_label(alpha_set, method, cost_bps)
            color, linestyle = _style(method, cost_bps)
            ax.plot(
                equity.index,
                equity[label].to_numpy(),
                color=color,
                linestyle=linestyle,
                linewidth=1.45,
                zorder=3 if cost_bps == 6.0 else 2,
            )
        ax.axhline(
            1.0,
            color="#666666",
            linestyle=(0, (4.0, 3.0)),
            linewidth=0.8,
            zorder=1,
        )

    for ax, alpha_set in drawdown_panels:
        for method, cost_bps in (
            ("Equal Weight", 0.0),
            ("MVO", 0.0),
            ("Equal Weight", 6.0),
            ("MVO", 6.0),
        ):
            label = _series_label(alpha_set, method, cost_bps)
            color, linestyle = _style(method, cost_bps)
            ax.plot(
                drawdown.index,
                drawdown[label].to_numpy(),
                color=color,
                linestyle=linestyle,
                linewidth=1.15,
                zorder=3 if cost_bps == 6.0 else 2,
            )
        ax.axhline(
            0.0,
            color="#666666",
            linestyle=(0, (4.0, 3.0)),
            linewidth=0.8,
            zorder=1,
        )

    ax_eq_pool.set_title(
        f"(a) Full Alpha Pool (N = {pool_count})", loc="left", pad=5
    )
    ax_eq_qual.set_title(
        f"(b) Qualified Alpha Subset (N = {qual_count})", loc="left", pad=5
    )
    ax_dd_pool.set_title("(c) Drawdown: Full Alpha Pool", loc="left", pad=5)
    ax_dd_qual.set_title(
        "(d) Drawdown: Qualified Alpha Subset", loc="left", pad=5
    )

    ax_eq_pool.set_ylabel(
        "Arithmetic cumulative net equity\n"
        "$E_t = 1 + \\sum_{s=1}^{t} R_s^{\\mathrm{net}}$\n"
        "(initial capital = 1.0)",
        fontsize=9.2,
    )
    ax_dd_pool.set_ylabel(
        "Drawdown from running peak\n"
        "$E_t - \\max_{s \\leq t} E_s$\n"
        "(initial-capital units)",
        fontsize=9.2,
    )

    equity_min = float(equity.to_numpy().min())
    equity_max = float(equity.to_numpy().max())
    equity_lower = min(0.5, np.floor(equity_min * 10.0) / 10.0)
    equity_upper = max(2.85, np.ceil(equity_max * 10.0) / 10.0)
    ax_eq_pool.set_ylim(equity_lower, equity_upper)
    ax_eq_pool.yaxis.set_major_locator(MultipleLocator(0.5))

    drawdown_min = float(drawdown.to_numpy().min())
    drawdown_lower = min(-0.5, np.floor(drawdown_min * 10.0) / 10.0)
    ax_dd_pool.set_ylim(drawdown_lower, 0.01)
    ax_dd_pool.yaxis.set_major_locator(MultipleLocator(0.1))

    x_min = returns.index.min()
    x_max = returns.index.max()
    for ax in (ax_eq_pool, ax_eq_qual, ax_dd_pool, ax_dd_qual):
        ax.set_xlim(x_min, x_max)
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonthday=1))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
        ax.set_axisbelow(True)
        ax.grid(True, which="major", color="#d9d9d9", linewidth=0.55, alpha=0.9)
        ax.tick_params(axis="both", direction="out", length=3.0, width=0.7, pad=2.5)
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)

    for ax in (ax_eq_pool, ax_eq_qual):
        ax.tick_params(labelbottom=False)

    n_bars = len(returns)
    start_text = x_min.strftime("%Y-%m-%d")
    end_text = x_max.strftime("%Y-%m-%d")

    fig.suptitle(
        f"{universe}: Walk-forward MVO vs. Equal Weight under Transaction Costs",
        x=0.5,
        y=0.985,
        fontsize=14.0,
        fontweight="bold",
        ha="center",
    )
    fig.text(
        0.5,
        0.947,
        f"Out-of-sample test period: {start_text} to {end_text} "
        f"({n_bars:,} hourly bars)",
        ha="center",
        va="center",
        fontsize=9.5,
        color="#333333",
    )
    fig.text(
        0.5,
        0.922,
        "Transaction costs: 0 bps (frictionless) vs. 6 bps round trip "
        "(3 bps per side); all series are net of costs",
        ha="center",
        va="center",
        fontsize=9.5,
        color="#333333",
    )

    legend_handles = [
        Line2D([0], [0], color=_EW_COLOR, linewidth=1.7, linestyle="-",
               label="Equal weight, 0 bps"),
        Line2D([0], [0], color=_MVO_COLOR, linewidth=1.7, linestyle="-",
               label="Walk-forward MVO, 0 bps"),
        Line2D([0], [0], color=_EW_COLOR, linewidth=1.7, linestyle=_DASH,
               label="Equal weight, 6 bps"),
        Line2D([0], [0], color=_MVO_COLOR, linewidth=1.7, linestyle=_DASH,
               label="Walk-forward MVO, 6 bps"),
    ]
    fig.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.909),
        ncol=4,
        frameon=False,
        columnspacing=1.8,
        handlelength=2.4,
        handletextpad=0.6,
    )

    fig.text(
        0.535,
        0.057,
        "Date (UTC), 2026",
        ha="center",
        va="center",
        fontsize=9.2,
    )
    fig.text(
        0.535,
        0.032,
        "Arithmetic, non-compounded equity: "
        "$E_t = 1 + \\sum_s R_s^{\\mathrm{net}}$; "
        "drawdown: $E_t - \\max_{s \\leq t} E_s$ in initial-capital units; "
        "$\\mathrm{MaxDD} = \\max(\\mathrm{peak} - E)$.",
        ha="center",
        va="center",
        fontsize=7.8,
        color="#444444",
    )
    fig.text(
        0.535,
        0.015,
        "Walk-forward MVO: Ledoit–Wolf shrinkage, 720-h lookback, "
        "weekly (168-h) rebalance, 25% weight cap.",
        ha="center",
        va="center",
        fontsize=7.8,
        color="#444444",
    )

    fig.subplots_adjust(
        left=0.090,
        right=0.985,
        top=0.855,
        bottom=0.145,
        hspace=0.115,
        wspace=0.075,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Re-render the Universe50 equity/drawdown figure from stored returns."
    )
    parser.add_argument(
        "--experiment-dir",
        type=Path,
        default=_DEFAULT_EXPERIMENT_DIR,
        help="Directory containing portfolio_returns.csv and metrics_comparison.csv.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output PNG path (default: <experiment-dir>/equity_drawdown_comparison_revised.png).",
    )
    args = parser.parse_args()

    returns, _, equity, drawdown, universe, pool_count, qual_count = (
        load_and_validate(args.experiment_dir)
    )
    output_path = args.output or (
        args.experiment_dir / "equity_drawdown_comparison_revised.png"
    )
    render(
        returns,
        equity,
        drawdown,
        universe,
        pool_count,
        qual_count,
        output_path,
    )
    print(f"Saved revised figure -> {output_path}")


if __name__ == "__main__":
    main()
