"""Recompute stored portfolio metrics with the audited definitions; compare old vs new.

Reads stored artifacts only (nothing is re-optimised or re-backtested):

* ``artifacts/quantcards/allocation/{alpha_level_mvo, alpha_level_mvo_6bps}/<U>/portfolio_returns.csv``
  (per-bar returns of every config at 0 bps and at the experiment's cost),
* the same experiments' ``consolidated_comparison_metrics.csv`` (old values),
* target weights for turnover: MVO ``portfolio_target_weights_*.parquet``
  and the rebuilt equal-weight panels in ``artifacts/quantcards/realistic_costs/weights/``,
* ``artifacts/quantcards/qualification/cost_evaluation{,_6bps}/four_portfolio_comparison_all_universes.csv``
  (old EW values, compared only).

Writes to ``artifacts/quantcards/metrics_audit/``:

* ``standard_metrics.csv``: every config, gross (0 bps) and net reported separately.
* ``old_vs_new.csv``: every stored metric vs its recomputed value, with a reason code.
* ``figures/``: equity + drawdown, rolling Sharpe, monthly PnL, cost analysis.

Integrity: metrics whose definition did not change (Sharpe, net return, MaxDD, annual
volatility, turnover, margin, legacy growth) must reproduce the stored values to their
rounding; gross - net must equal turnover * cost / 2e4 on every bar. Otherwise the
script aborts.

Usage::

    python scripts/quantcards/recompute_metrics.py
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import MVO_6BPS_DIR, MVO_3BPS_DIR, QUALIFICATION_DIR, REALISTIC_COSTS_DIR, METRICS_AUDIT_DIR  # noqa: E402
from shared.evaluation.metrics import (  # noqa: E402
    MAXDD_UNITS,
    PERIODS_PER_YEAR_1H,
    annualized_return,
    annualized_volatility,
    cagr,
    calmar_ratio,
    cost_series,
    cumulative_cost,
    drawdown_series,
    equity_curve,
    max_drawdown,
    normalize_metric_columns,
    rolling_sharpe,
    sharpe_ratio,
    turnover_from_weights,
)

logger = logging.getLogger("recompute_metrics")

PPY = PERIODS_PER_YEAR_1H
UNIVERSES = ["Universe20", "Universe50", "Universe80", "Universe100"]
EXPERIMENTS = {  # name -> (directory, cost bps, MVO method label)
    "alpha_level_mvo": (MVO_3BPS_DIR, 3.0, "MVO"),
    "alpha_level_mvo_6bps": (MVO_6BPS_DIR, 6.0, "MVO"),
}
EW_WEIGHTS = REALISTIC_COSTS_DIR / "weights"
COST_EVAL = {
    3.0: QUALIFICATION_DIR / "cost_evaluation" / "four_portfolio_comparison_all_universes.csv",
    6.0: QUALIFICATION_DIR / "cost_evaluation_6bps" / "four_portfolio_comparison_all_universes.csv",
}
SET_SHORT = {"Alpha Pool": "Pool", "Qualified Alphas": "Qual"}
SET_FILE = {"Alpha Pool": "Alpha_Pool", "Qualified Alphas": "Qualified_Alphas"}

# Tolerances = half of the stored rounding (plus float slack).
TOL = {"Net Sharpe": 5.1e-4, "Net Return": 5.1e-5, "Legacy Additive-Equity Growth": 5.1e-5, "MaxDD": 5.1e-5,
       "Annual Vol": 5.1e-5, "Hourly Turnover": 5.1e-5, "Daily Turnover": 5.1e-5, "Margin (bps)": 5.1e-3,
       "Cumulative Cost": 5.1e-5}


def load_weights(exp_dir: Path, universe: str, alpha_set: str, method: str) -> pd.DataFrame:
    if method == "Equal Weight":
        return pd.read_parquet(EW_WEIGHTS / f"{universe}_{SET_FILE[alpha_set]}_EW.parquet")
    tag = "pool" if alpha_set == "Alpha Pool" else "qual"
    return pd.read_parquet(exp_dir / universe / f"portfolio_target_weights_{tag}.parquet")


def metric_row(net: pd.Series, turnover: pd.Series, cost_bps: float) -> dict[str, float]:
    valid = net.notna()
    total = float(net[valid].sum())
    sum_turn = float(turnover[valid].sum())
    return {
        "Sharpe": sharpe_ratio(net, PPY),
        "Net Return": total,
        "Annualized Return": annualized_return(net, PPY),
        "Legacy Additive-Equity Growth": cagr(net, PPY),
        "MaxDD": max_drawdown(net),
        "Annual Vol": annualized_volatility(net, PPY),
        "Calmar": calmar_ratio(net, PPY),
        "Hourly Turnover": float(turnover[valid].mean()),
        "Daily Turnover": float(turnover[valid].mean() * 24.0),
        "Cumulative Cost": cumulative_cost(turnover, cost_bps, net),
        "Margin (bps)": total / sum_turn * 1e4 if sum_turn > 0 else float("nan"),
        "Periods": int(valid.sum()),
    }


def compare(rows: list[dict], key: dict, old: pd.Series, new: dict, cost_bps: float) -> None:
    """Append one old-vs-new record per stored metric; assert unchanged definitions reproduce."""
    pairs = [
        # (stored column, new value, reason code, definition changed?)
        ("Net Sharpe", new["Sharpe"], "unchanged", False),
        ("Net Return", new["Net Return"], "unchanged", False),
        ("MaxDD", new["MaxDD"], "F6 rename only (was 'Max Drawdown')", False),
        ("Annual Vol", new["Annual Vol"], "unchanged", False),
        ("Hourly Turnover", new["Hourly Turnover"], "unchanged", False),
        ("Daily Turnover", new["Daily Turnover"], "unchanged", False),
        ("Margin (bps)", new["Margin (bps)"], "unchanged", False),
        ("Legacy Additive-Equity Growth", new["Legacy Additive-Equity Growth"], "F1 legacy value reproduced (was 'CAGR')", False),
        ("Cumulative Cost", new["Cumulative Cost"], "F4 exact sum (no NaN bars in these runs)", False),
    ]
    for col, new_val, reason, _ in pairs:
        if col not in old.index or pd.isna(old[col]):
            continue
        o = float(old[col])
        diff = new_val - o
        if col in TOL and np.isfinite(new_val) and abs(diff) > TOL[col]:
            raise AssertionError(f"{key} {col}: stored {o} vs recomputed {new_val} (diff {diff:.3g})")
        rows.append({**key, "Metric": col, "Old Value": o, "New Value": new_val, "Abs Diff": diff,
                     "Rel Diff": diff / abs(o) if o else np.nan, "Reason": reason})
    # Corrected metrics: old (legacy) vs new definition
    legacy = float(old["Legacy Additive-Equity Growth"]) if pd.notna(old.get("Legacy Additive-Equity Growth")) else np.nan
    for col, old_val, new_val, reason in [
        ("Annualized Return (vs legacy 'CAGR')", legacy, new["Annualized Return"],
         "F1 corrected: mean(R)*8760 replaces compounded additive equity"),
        ("Calmar", legacy / float(old["MaxDD"]) if float(old["MaxDD"]) > 0 else np.nan, new["Calmar"],
         "F5 corrected: Annualized Return / MaxDD (old: legacy CAGR / MaxDD)"),
    ]:
        diff = new_val - old_val if np.isfinite(old_val) and np.isfinite(new_val) else np.nan
        rows.append({**key, "Metric": col, "Old Value": old_val, "New Value": new_val, "Abs Diff": diff,
                     "Rel Diff": diff / abs(old_val) if np.isfinite(diff) and old_val else np.nan, "Reason": reason})


def figures(fig_dir: Path, exp: str, universe: str, series: dict[str, pd.Series], cost_bps: float, turnovers: dict[str, pd.Series]) -> None:
    fig_dir.mkdir(parents=True, exist_ok=True)
    nets = {k: v for k, v in series.items() if not k.endswith("(0.0 bps)")}
    gross = {k: v for k, v in series.items() if k.endswith("(0.0 bps)")}

    # 1. Equity + drawdown (net)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(13, 8), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    for k, r in nets.items():
        a1.plot(equity_curve(r), label=f"{k}  Sharpe {sharpe_ratio(r, PPY):.2f}  AnnRet {annualized_return(r, PPY):.1%}  MaxDD {max_drawdown(r):.3f}", lw=1.3)
        a2.plot(drawdown_series(r), lw=1.0)
    a1.axhline(1.0, color="grey", ls=":", lw=1)
    a1.set_ylabel("Additive equity E_t (initial capital = 1)")
    a1.set_title(f"{universe} · {exp} · net of {cost_bps:.1f} bps round trip", fontweight="bold")
    a1.legend(fontsize=8, loc="upper left")
    a2.set_ylabel(f"Drawdown ({MAXDD_UNITS})")
    for a in (a1, a2):
        a.grid(alpha=0.4, ls=":")
    fig.tight_layout(); fig.savefig(fig_dir / f"{universe}_equity_drawdown.png", dpi=140); plt.close(fig)

    # 2. Rolling Sharpe (720h), gross and net
    fig, ax = plt.subplots(figsize=(13, 4.5))
    for k, r in {**gross, **nets}.items():
        ax.plot(rolling_sharpe(r, 720, PPY), label=k, lw=1.1, ls="-" if k in gross else "--")
    ax.axhline(0, color="black", ls=":", lw=1)
    ax.set_ylabel("Rolling 720h Sharpe (annualized)")
    ax.set_title(f"{universe} · rolling Sharpe (solid = gross, dashed = net)", fontweight="bold")
    ax.legend(fontsize=7.5, ncol=2); ax.grid(alpha=0.4, ls=":")
    fig.tight_layout(); fig.savefig(fig_dir / f"{universe}_rolling_sharpe.png", dpi=140); plt.close(fig)

    # 3. Monthly additive PnL (net)
    monthly = pd.DataFrame({k: r.resample("MS").sum() for k, r in nets.items()})
    fig, ax = plt.subplots(figsize=(13, 4.5))
    monthly.index = monthly.index.strftime("%Y-%m")
    monthly.plot.bar(ax=ax, width=0.8)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("Monthly net PnL (initial-capital units)")
    ax.set_title(f"{universe} · monthly net PnL ({cost_bps:.1f} bps)", fontweight="bold")
    ax.legend(fontsize=8); ax.grid(alpha=0.4, ls=":", axis="y")
    fig.tight_layout(); fig.savefig(fig_dir / f"{universe}_monthly_pnl.png", dpi=140); plt.close(fig)

    # 4. Cost analysis: gross vs net equity and cumulative cost
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(14, 4.8))
    for k_net, r_net in nets.items():
        k_gross = k_net.replace(f"({cost_bps:.1f} bps)", "(0.0 bps)")
        line, = a1.plot(equity_curve(series[k_gross]), lw=1.2, label=f"{k_gross.split(' (')[0]} gross")
        a1.plot(equity_curve(r_net), lw=1.2, ls="--", color=line.get_color())
        a2.plot(cost_series(turnovers[k_net], cost_bps).cumsum(), lw=1.2, color=line.get_color(), label=k_net.split(" (")[0])
    a1.axhline(1.0, color="grey", ls=":", lw=1)
    a1.set_title("Gross (solid) vs net (dashed) additive equity", fontweight="bold")
    a2.set_title(f"Cumulative transaction cost at {cost_bps:.1f} bps RT", fontweight="bold")
    a2.set_ylabel("Initial-capital units")
    for a in (a1, a2):
        a.legend(fontsize=8); a.grid(alpha=0.4, ls=":")
    fig.tight_layout(); fig.savefig(fig_dir / f"{universe}_cost_analysis.png", dpi=140); plt.close(fig)


def run(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    std_rows: list[dict] = []
    cmp_rows: list[dict] = []
    for exp, (exp_dir, cost, mvo_label) in EXPERIMENTS.items():
        consolidated = normalize_metric_columns(pd.read_csv(exp_dir / "consolidated_comparison_metrics.csv"))
        for universe in UNIVERSES:
            rets = pd.read_csv(exp_dir / universe / "portfolio_returns.csv", index_col=0, parse_dates=True)
            series = {c: rets[c] for c in rets.columns}
            turnovers: dict[str, pd.Series] = {}
            for alpha_set in ("Alpha Pool", "Qualified Alphas"):
                for method_key, method_label in (("Equal Weight", "Equal Weight"), ("MVO", mvo_label)):
                    w = load_weights(exp_dir, universe, alpha_set, method_key)
                    turn = turnover_from_weights(w, rets.index)
                    col0 = f"{SET_SHORT[alpha_set]} — {method_label} (0.0 bps)"
                    colc = f"{SET_SHORT[alpha_set]} — {method_label} ({cost:.1f} bps)"
                    gross, net = rets[col0], rets[colc]
                    turnovers[colc] = turn
                    # Cost reconciliation on every bar: gross - net == turnover * c / 2e4
                    resid = (gross - net - cost_series(turn, cost)).abs().max()
                    if resid > 1e-12:
                        raise AssertionError(f"{exp} {universe} {colc}: gross-net != cost (max resid {resid:.3g})")
                    for basis, r, c in (("gross", gross, 0.0), ("net", net, cost)):
                        m = metric_row(r, turn, c)
                        std_rows.append({"Experiment": exp, "Universe": universe, "Alpha Set": alpha_set,
                                         "Method": method_label, "Cost (bps)": c, "Basis": basis, **m})
                        old = consolidated[(consolidated["Universe"] == universe) & (consolidated["Alpha Set"] == alpha_set)
                                           & (consolidated["Method"] == method_label) & np.isclose(consolidated["Cost (bps)"], c)]
                        if len(old) != 1:
                            raise AssertionError(f"{exp} {universe} {alpha_set} {method_label} {c}: {len(old)} stored rows")
                        key = {"Source": f"experiments/{exp}", "Universe": universe, "Alpha Set": alpha_set,
                               "Method": method_label, "Cost (bps)": c}
                        compare(cmp_rows, key, old.iloc[0], m, c)
                        # EW rows also appear in the multi-universe cost-evaluation tables
                        if method_key == "Equal Weight" and c in (0.0, cost):
                            ce = normalize_metric_columns(pd.read_csv(COST_EVAL[cost])).rename(
                                columns={"Turnover": "Hourly Turnover", "Margin": "Margin (bps)"})
                            ce_row = ce[(ce["Universe"] == universe) & (ce["Portfolio"] == alpha_set) & np.isclose(ce["Cost (bps)"], c)]
                            if len(ce_row) == 1:
                                compare(cmp_rows, {**key, "Source": str(COST_EVAL[cost].relative_to(_REPO_ROOT).as_posix())}, ce_row.iloc[0], m, c)
            if exp == "alpha_level_mvo_6bps":
                figures(out_dir / "figures", exp, universe, series, cost, turnovers)
            logger.info("%s %s done", exp, universe)

    std = pd.DataFrame(std_rows)
    cmp = pd.DataFrame(cmp_rows)
    std.to_csv(out_dir / "standard_metrics.csv", index=False)
    cmp.to_csv(out_dir / "old_vs_new.csv", index=False)
    changed = cmp[cmp["Reason"].str.startswith(("F1 corrected", "F5"))]
    unchanged = cmp[~cmp.index.isin(changed.index)]
    logger.info("Compared %d stored values: %d reproduced within rounding, %d corrected-definition rows",
                len(cmp), len(unchanged), len(changed))
    logger.info("Max |diff| among unchanged definitions: %s",
                unchanged.groupby("Metric")["Abs Diff"].apply(lambda s: float(s.abs().max())).to_dict())


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-dir", default=str(METRICS_AUDIT_DIR))
    run(Path(parser.parse_args().out_dir))


if __name__ == "__main__":
    main()
