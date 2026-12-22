"""Performance of the testnet real-order books (figures + metrics.json).

Reads a copy of the paper-trading runtime folder (``execution/``, ``dashboard/data.json``)
and writes the figures and numbers used by ``paper_trading/TESTNET_PERFORMANCE_REPORT.md``.
Only the books traded on the Binance Futures testnet are covered; the shadow books and
cost scenarios are not.

Usage::

    python scripts/paper_trading/testnet_report.py \
        --snapshot-dir artifacts/paper_trading/snapshots/final_2026-11-26 \
        --out-dir paper_trading/testnet_report_assets
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from shared.evaluation.metrics import (  # noqa: E402
    PERIODS_PER_YEAR_1H,
    annualized_volatility,
    drawdown_series,
    max_drawdown,
    sharpe_ratio,
)
from shared.paths import PAPER_TRADING_DIR, PROJECT_ROOT  # noqa: E402

# Categorical slots 1-4 (blue, orange, aqua, yellow) of the validated reference palette,
# fixed per universe; neutral inks for account / house.
COLORS = {"Universe20": "#257de0", "Universe50": "#f47230", "Universe80": "#00b894", "Universe100": "#f2a600"}
INK, INK_2, GRID, CRITICAL = "#191919", "#666666", "#e6e6e6", "#d03b3b"
ACCOUNT, HOUSE = "account", "house"


def short(book: str) -> str:
    """'Universe20_testnet|Alpha Pool|Equal Weight' -> 'Universe20'."""
    return book.split("|")[0].replace("_testnet", "")


def _style(ax: plt.Axes) -> None:
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bbbbbb")
    ax.tick_params(colors=INK_2, labelsize=8)
    ax.xaxis.set_major_locator(mdates.DayLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))


def _shade_frozen(ax: plt.Axes, blocked: pd.DatetimeIndex) -> None:
    """Grey bands over runs of consecutive cycles in which no order was sent."""
    if not len(blocked):
        return
    runs, start, prev = [], blocked[0], blocked[0]
    for t in blocked[1:]:
        if t - prev > pd.Timedelta("1h"):
            runs.append((start, prev))
            start = t
        prev = t
    runs.append((start, prev))
    for a, b in runs:
        ax.axvspan(a, b + pd.Timedelta("1h"), color="#9c9c9c", alpha=0.15, linewidth=0)


def _end_labels(ax: plt.Axes, x: pd.Timestamp, items: list[tuple[str, float]], min_gap: float) -> None:
    """Text labels at the right end of lines, nudged apart vertically so they never overlap."""
    placed: list[float] = []
    for text, y in sorted(items, key=lambda t: t[1]):
        y_txt = max(y, placed[-1] + min_gap) if placed else y
        placed.append(y_txt)
        ax.annotate(text, (x, y), xytext=(x + pd.Timedelta("4h"), y_txt), textcoords="data",
                    fontsize=8, color=INK, va="center")


def load(snapshot: Path) -> dict:
    data = json.loads((snapshot / "dashboard" / "data.json").read_text(encoding="utf-8"))
    ex = snapshot / "execution"
    perf = pd.read_csv(ex / "book_equity.csv")
    perf["bar"] = pd.to_datetime(perf["bar"], utc=True)
    equity = pd.read_csv(ex / "equity.csv")
    equity["bar"] = pd.to_datetime(equity["bar"], utc=True)
    orders = pd.read_csv(ex / "orders.csv", low_memory=False)
    skipped = pd.read_csv(ex / "skipped.csv")
    ledger = json.loads((ex / "ledger.json").read_text(encoding="utf-8"))
    return {"data": data, "perf": perf, "equity": equity, "orders": orders, "skipped": skipped, "ledger": ledger}


def book_metrics(perf: pd.DataFrame, books: list[str], capital: float, active_end: pd.Timestamp) -> tuple[dict, dict]:
    """Per-book numbers. Returns (metrics, per-book return series incl. a zero start point)."""
    pnl = perf.pivot(index="bar", columns="book", values="pnl").sort_index()
    last = perf.sort_values("bar").groupby("book").tail(1).set_index("book")
    hours = max(len(pnl) - 1, 1)  # same convention as paper_trading/dashboard.py
    start = pnl.index[0] - pd.Timedelta("1h")
    out, series = {}, {}
    for book in books:
        curve = pd.concat([pd.Series([0.0], index=[start]), pnl[book]]) / capital  # cumulative return, additive
        rets = curve.diff().dropna()
        rets_all = pd.concat([pd.Series([0.0], index=[start]), rets])
        active = rets[rets.index <= active_end]
        steps = rets.index.to_series().diff().dropna()
        row = last.loc[book]
        out[book] = {
            "pnl_usdt": float(row["pnl"]),
            "return": float(row["pnl"]) / capital,
            "pnl_before_fees_usdt": float(row["pnl"] + row["fees"]),
            "fees_usdt": float(row["fees"]),
            "funding_usdt": float(row["funding"]),
            "traded_usdt": float(row["traded"]),
            "crossed_usdt": float(row["crossed"]),
            "crossed_share": float(row["crossed"] / row["traded"]) if row["traded"] else float("nan"),
            "turnover_per_hour": float(row["traded"]) / capital / hours,
            "gross_usdt": float(row["gross"]),
            "net_usdt": float(row["net"]),
            "positions": int(row["positions"]),
            "max_drawdown": max_drawdown(rets_all),
            "peak_return": float(curve.max()),
            "peak_time": str(curve.idxmax()),
            "trough_return": float(curve.min()),
            "active_hours": int(len(active)),
            "active_return": float(active.sum()),
            "active_sharpe": sharpe_ratio(active, PERIODS_PER_YEAR_1H),
            "active_vol": annualized_volatility(active, PERIODS_PER_YEAR_1H),
            "active_hit_rate": float((active > 0).mean()),
            "frozen_return": float(rets[rets.index > active_end].sum()),
            "max_step_hours": float(steps.max() / pd.Timedelta("1h")),
        }
        series[book] = rets_all
    return out, series


def execution_stats(orders: pd.DataFrame, equity: pd.DataFrame, skipped: pd.DataFrame, total_capital: float) -> dict:
    """Same definitions as paper_trading/dashboard.py, plus blocked cycles."""
    sent = orders[orders["sent"] == True]  # noqa: E712
    filled = sent[sent["executed_qty"] > 0]
    traded = float((filled["executed_qty"] * filled["avg_price"]).sum())
    fees = float(filled["fee_usdt"].sum())
    per_bar = sent.groupby("bar")["notional"].sum() / total_capital
    errors = sent["error"].dropna().astype(str)
    return {
        "cycles": int(len(equity)),
        "cycles_traded": int(sent["bar"].nunique()),
        "cycles_blocked": int((~equity["live"].astype(bool)).sum()),
        "orders_sent": int(len(sent)),
        "orders_filled": int(len(filled)),
        "orders_error": int((sent["status"] == "error").sum()),
        "fills_without_trade_details": int(errors.str.startswith("filled, but trade details").sum()),
        "fills_repaired": int(errors.str.startswith("fill fields repaired").sum()),
        "traded_usdt": traded,
        "fees_usdt": fees,
        "fee_bps_per_side": fees / traded * 1e4 if traded > 0 else float("nan"),
        "median_mainnet_half_spread_bps": float(orders["mainnet_half_spread_bps"].median()),
        "median_testnet_slippage_bps": float(filled["slippage_bps_vs_testnet_mid"].median()),
        "mean_abs_testnet_slippage_bps": float(filled["slippage_bps_vs_testnet_mid"].abs().mean()),
        "median_orders_per_cycle": float(sent.groupby("bar").size().median()),
        "median_cycle_turnover": float(per_bar.median()),
        "skipped_by_reason": {str(k): int(v) for k, v in skipped["reason"].value_counts().items()},
        "error_messages": sorted(set(sent.loc[sent["status"] == "error", "error"].astype(str))),
    }


def account_stats(equity: pd.DataFrame, perf: pd.DataFrame, ledger: dict, books: list[str]) -> dict:
    eq = equity.set_index("bar")
    pnl = perf.pivot(index="bar", columns="book", values="pnl").sort_index()
    gap = pnl[ACCOUNT] - pnl.drop(columns=ACCOUNT).sum(axis=1)
    jumps = gap.diff()
    peak_t = eq["margin_balance"].idxmax()
    trough_t = eq.loc[peak_t:, "margin_balance"].idxmin()
    return {
        "start_margin_balance": float(ledger["start_margin_balance"]),
        "first_wallet_balance": float(eq["wallet_balance"].iloc[0]),
        "final_wallet_balance": float(eq["wallet_balance"].iloc[-1]),
        "final_margin_balance": float(eq["margin_balance"].iloc[-1]),
        "final_unrealized_pnl": float(eq["unrealized_pnl"].iloc[-1]),
        "peak_margin_balance": float(eq["margin_balance"].max()),
        "peak_time": str(peak_t),
        "trough_after_peak": float(eq.loc[trough_t, "margin_balance"]),
        "trough_time": str(trough_t),
        "median_gross_notional": float(eq["gross_notional"].median()),
        "median_net_notional": float(eq["net_notional"].median()),
        "account_pnl": float(pnl[ACCOUNT].iloc[-1]),
        "books_pnl_sum": float(pnl[books].iloc[-1].sum()),
        "house_pnl": float(pnl[HOUSE].iloc[-1]),
        "unattributed": float(gap.iloc[-1]),
        "unattributed_jumps": {str(k): float(v) for k, v in jumps[jumps.abs() > 2].items()},
        "house_jumps": {str(k): float(v) for k, v in pnl[HOUSE].diff()[pnl[HOUSE].diff().abs() > 20].items()},
    }


def fig_dashboard(perf: pd.DataFrame, books: list[str], metrics: dict, blocked, path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.2), sharex=True, sharey=True)
    for ax, book in zip(axes.flat, books):
        b = perf[perf["book"] == book].set_index("bar").sort_index()
        name, m = short(book), metrics[book]
        _shade_frozen(ax, blocked)
        ax.axhline(0, color=INK_2, linewidth=0.8)
        ax.plot(b.index, b["pnl"], color=COLORS[name], linewidth=2, label="PnL sau phí")
        ax.plot(b.index, b["pnl"] + b["fees"], color=COLORS[name], linewidth=1.2, linestyle="--", label="PnL trước phí")
        ax.plot(b.index, -b["fees"], color=INK_2, linewidth=1, linestyle=":", label="Phí tích luỹ (âm)")
        ax.set_title(
            f"{name} (testnet)  ·  PnL {m['pnl_usdt']:+,.0f} USDT ({m['return']:+.1%})  ·  MaxDD {m['max_drawdown']:.1%}",
            fontsize=10, color=INK, loc="left",
        )
        _style(ax)
        ax.annotate(f"{m['pnl_usdt']:+,.0f}", (b.index[-1], b["pnl"].iloc[-1]), xytext=(4, 0),
                    textcoords="offset points", fontsize=8, color=INK, va="center")
        ax.set_xlim(b.index[0] - pd.Timedelta("6h"), b.index[-1] + pd.Timedelta("14h"))
    for ax in axes[:, 0]:
        ax.set_ylabel("USDT (vốn 3,750 / book)", fontsize=9, color=INK_2)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    handles.append(plt.Rectangle((0, 0), 1, 1, color="#9c9c9c", alpha=0.3))
    labels.append("Cycle bị chặn lệnh (risk guard / rate limit)")
    fig.legend(handles, labels, loc="lower center", ncol=4, frameon=False, fontsize=9)
    fig.suptitle("Binance testnet: PnL tích luỹ của 4 book Alpha Pool · Equal Weight (UTC)",
                 fontsize=12, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.05, 1, 0.97))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def fig_overlay(perf: pd.DataFrame, books: list[str], capital: float, blocked, path: Path) -> None:
    pnl = perf.pivot(index="bar", columns="book", values="pnl").sort_index()
    fig, ax = plt.subplots(figsize=(12, 5))
    _shade_frozen(ax, blocked)
    ax.axhline(0, color=INK_2, linewidth=0.8)
    ends: list[tuple[str, float]] = []
    for book in books:
        name = short(book)
        y = pnl[book] / capital * 100
        ax.plot(y.index, y, color=COLORS[name], linewidth=2, label=name)
        ends.append((f"{name} {y.iloc[-1]:+.1f}%", float(y.iloc[-1])))
    total = pnl[books].sum(axis=1) / (capital * len(books)) * 100
    ax.plot(total.index, total, color=INK, linewidth=1.5, linestyle="--", label="Tổng 4 book")
    ends.append((f"Tổng 4 book {total.iloc[-1]:+.1f}%", float(total.iloc[-1])))
    _end_labels(ax, total.index[-1], ends, min_gap=0.9)
    _style(ax)
    ax.set_ylabel("% vốn của book (cộng dồn, sau phí)", fontsize=9, color=INK_2)
    ax.set_title("Lợi nhuận tích luỹ theo universe (Universe 20 / 50 / 80 / 100, testnet)", fontsize=11, color=INK, loc="left")
    ax.legend(frameon=False, fontsize=9, loc="upper left", ncol=5)
    ax.set_xlim(pnl.index[0] - pd.Timedelta("6h"), pnl.index[-1] + pd.Timedelta("26h"))
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def fig_drawdown(series: dict, books: list[str], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.axhline(0, color=INK_2, linewidth=0.8)
    for book in books:
        name = short(book)
        dd = drawdown_series(series[book]) * 100
        ax.plot(dd.index, dd, color=COLORS[name], linewidth=1.8, label=f"{name}  (MaxDD {-dd.min():.1f}%)")
    _style(ax)
    ax.set_ylabel("Drawdown, % vốn của book", fontsize=9, color=INK_2)
    ax.set_title("Drawdown (underwater) của từng book trên testnet", fontsize=11, color=INK, loc="left")
    ax.legend(frameon=False, fontsize=9, loc="lower left", ncol=4)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot-dir", type=Path, default=PAPER_TRADING_DIR,
                        help="copy of the runtime folder (needs execution/ and dashboard/data.json)")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "paper_trading" / "testnet_report_assets")
    args = parser.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    src = load(args.snapshot_dir)
    data, perf, equity = src["data"], src["perf"], src["equity"]
    books = list(data["executed_books"])
    capital = float(data["capital_usdt"])
    blocked = equity.loc[~equity["live"].astype(bool), "bar"].sort_values()
    blocked_idx = pd.DatetimeIndex(blocked)
    state = json.loads((args.snapshot_dir / "state" / "state.json").read_text(encoding="utf-8"))
    peak_guard = float(state["peak_margin_balance"])  # the peak the drawdown guard compares against
    # Phase 1: every cycle traded, from the ledger start up to the first cycle in which
    # orders were blocked. Phase 2: the rest, mostly blocked by the drawdown guard.
    first_freeze = blocked_idx[blocked_idx > perf["bar"].min()][0]
    active_end = perf.loc[perf["bar"] < first_freeze, "bar"].max()

    metrics, series = book_metrics(perf, books, capital, active_end)
    total = {
        "pnl_usdt": sum(m["pnl_usdt"] for m in metrics.values()),
        "fees_usdt": sum(m["fees_usdt"] for m in metrics.values()),
        "funding_usdt": sum(m["funding_usdt"] for m in metrics.values()),
    }
    total["return"] = total["pnl_usdt"] / (capital * len(books))
    total["pnl_before_fees_usdt"] = total["pnl_usdt"] + total["fees_usdt"]
    out = {
        "window": {
            "first_cycle": str(equity["bar"].min()),
            "ledger_start": str(perf["bar"].min()),
            "active_end": str(active_end),
            "freeze_start": str(first_freeze),
            "last_cycle": str(equity["bar"].max()),
        },
        "capital_usdt": capital,
        "books": metrics,
        "books_total": total,
        "execution": execution_stats(src["orders"], equity, src["skipped"], capital * len(books)),
        "account": {**account_stats(equity, perf, src["ledger"], books), "guard_peak": peak_guard},
        "check_dashboard": {
            b: abs(metrics[b]["pnl_usdt"] - data["book_perf"][b]["latest"]["pnl"]) < 1e-6 for b in books
        },
    }

    # PnL per UTC day (change of the last recorded cumulative PnL of each day), USDT.
    pnl_wide = perf.pivot(index="bar", columns="book", values="pnl").sort_index()
    daily_end = pnl_wide.groupby(pnl_wide.index.floor("D")).last()
    daily = daily_end.diff()
    daily.iloc[0] = daily_end.iloc[0]
    out["daily_pnl_usdt"] = {str(d.date()): {short(b): float(daily.loc[d, b]) for b in [*books, HOUSE, ACCOUNT]} for d in daily.index}

    # Why the curves have gaps: hours after the ledger start without a ledger row.
    ledger_start, last_bar = perf["bar"].min(), equity["bar"].max()
    hours = pd.date_range(ledger_start, last_bar, freq="h")
    recorded = pd.DatetimeIndex(perf["bar"].unique())
    gaps = {
        "guard": blocked_idx[blocked_idx >= ledger_start],         # cycle ran, orders blocked by the guard
        "ban": hours.difference(pd.DatetimeIndex(equity["bar"])),  # cycle failed (IP ban), no equity row
    }
    out["gaps"] = {
        "hours_in_window": int(len(hours)),
        "hours_with_ledger_point": int(len(recorded)),
        "blocked_by_guard": [str(t) for t in gaps["guard"]],
        "failed_ip_ban": [str(t) for t in gaps["ban"]],
        "traded_after_freeze": [str(t) for t in recorded[recorded >= first_freeze]],
    }

    fig_dashboard(perf, books, metrics, blocked_idx, args.out_dir / "pnl_dashboard_4_universes.png")
    fig_overlay(perf, books, capital, blocked_idx, args.out_dir / "pnl_overlay.png")
    fig_drawdown(series, books, args.out_dir / "drawdown_4_universes.png")
    (args.out_dir / "metrics.json").write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")
    print(json.dumps(out, indent=2, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
