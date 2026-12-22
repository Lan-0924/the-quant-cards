"""Static monitoring dashboard: ``<runtime>/dashboard/{index.html,data.json}`` (default runtime: ``artifacts/paper_trading``).

The page is a single HTML file that polls ``data.json``. This module only reads
paper trading output; it never talks to the exchange and never reads the secret.
"""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path
from typing import Any

import pandas as pd

from .config import PaperConfig, base_universe, book_slug, is_testnet_universe
from .ledger import Ledger
from .state import atomic_write_bytes, read_json

SCENARIOS = ("flat_0bps", "flat_6bps", "taker_fee", "realistic_taker", "maker_bound")
PAGE = Path(__file__).with_name("dashboard.html")


def _clean(value: Any) -> Any:
    """Make a value JSON-safe: NaN/inf become null, timestamps become ISO strings."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if hasattr(value, "item"):
        return _clean(value.item())
    return value


def _read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def build_data(cfg: PaperConfig) -> dict:
    """Collect everything the page shows into one dict."""
    state = read_json(cfg.state_dir / "state.json", {})
    data: dict[str, Any] = {
        "generated": pd.Timestamp.now(tz="UTC"),
        "executed_books": list(cfg.executed_books),
        "capital_usdt": cfg.capital_usdt,
        "total_capital_usdt": cfg.total_capital_usdt,
        "live_start": cfg.live_start,
        "first_realtime_bar": state.get("first_cycle_bar"),
        "last_cycle_bar": state.get("last_cycle_bar"),
        "last_executed_bar": state.get("last_executed_bar"),
        "kill_switch": cfg.kill_file.exists(),
        "symbols_tracked": len(state.get("symbols", [])),
    }

    equity = _read_csv(cfg.execution_dir / "equity.csv")
    data["equity"] = (
        equity[["time", "live", "wallet_balance", "margin_balance", "unrealized_pnl", "gross_notional", "net_notional", "positions"]]
        .to_dict("records")
        if len(equity)
        else []
    )

    # Positions next to targets: the whole account, and each book's own share.
    positions = _read_csv(cfg.execution_dir / "positions.csv")
    last_target = read_json(cfg.execution_dir / "last_target.json") or {}
    book_targets = {b: pd.Series(v.get("weights", {}), dtype="float64") for b, v in (last_target.get("books") or {}).items()}
    data["target_dropped"] = {b: v.get("dropped_symbols", []) for b, v in (last_target.get("books") or {}).items()}
    combined = pd.Series(last_target.get("combined", {}), dtype="float64")
    views: dict[str, list] = {}
    prices: dict[str, float] = {}
    if len(positions):
        last = positions[positions["bar"] == positions["bar"].iloc[-1]].set_index("symbol")
        prices = {str(k): float(v) for k, v in last["mark_price"].items() if pd.notna(v)}
        views["account"] = _position_rows(last["notional"].astype(float).to_dict(), combined * cfg.total_capital_usdt)
        data["positions_bar"] = positions["bar"].iloc[-1]
    ledger = Ledger.load(cfg.execution_dir / "ledger.json")
    if ledger is not None:
        for name in cfg.executed_books:
            book = ledger.books.get(name)
            if book is None:
                continue
            marks = {**ledger.marks, **prices}
            held = {s: q * marks.get(s, 0.0) for s, q in book.qty.items()}
            views[name] = _position_rows(held, book_targets.get(name, pd.Series(dtype="float64")) * cfg.capital_usdt)
    data["position_views"] = views

    # Per-book performance from the ledger, one row per cycle.
    perf = _read_csv(cfg.execution_dir / "book_equity.csv")
    data["book_perf"] = {}
    if len(perf):
        perf["t"] = pd.to_datetime(perf["time"], utc=True)
        times = sorted(perf["t"].unique())
        data["book_perf_times"] = [int(pd.Timestamp(t).timestamp()) for t in times]
        hours = max(len(times) - 1, 1)
        for name, group in perf.groupby("book"):
            group = group.set_index("t").reindex(times)
            latest = group.iloc[-1]
            capital = cfg.capital_usdt if name in cfg.executed_books else None
            data["book_perf"][name] = {
                "pnl": [None if pd.isna(v) else round(float(v), 4) for v in group["pnl"]],
                "latest": {
                    "pnl": latest["pnl"], "gross": latest["gross"], "net": latest["net"], "positions": latest["positions"],
                    "fees": latest["fees"], "funding": latest["funding"], "traded": latest["traded"], "crossed": latest["crossed"],
                    "return": latest["pnl"] / capital if capital else None,
                    "turnover": latest["traded"] / capital / hours if capital and pd.notna(latest["traded"]) else None,
                },
            }
        data["ledger_started"] = ledger.started_bar if ledger is not None else None

    orders = _read_csv(cfg.execution_dir / "orders.csv")
    data["orders"], data["execution"] = [], {}
    if len(orders):
        sent = orders[orders["sent"] == True]  # noqa: E712
        if len(sent):
            last_bar = sent["bar"].iloc[-1]
            cols = ["symbol", "side", "notional", "status", "avg_price", "slippage_bps_vs_testnet_mid", "mainnet_half_spread_bps", "fee_usdt", "error"]
            data["orders"] = sent[sent["bar"] == last_bar][cols].to_dict("records")
            data["orders_bar"] = last_bar
            filled = sent[sent["executed_qty"] > 0]
            traded = float((filled["executed_qty"] * filled["avg_price"]).sum())
            fees = float(filled["fee_usdt"].sum())
            per_bar = sent.groupby("bar").agg(
                orders=("symbol", "size"),
                errors=("status", lambda s: int((s == "error").sum())),
                traded=("notional", "sum"),
            )
            data["execution"] = {
                "orders_sent": len(sent),
                "orders_filled": len(filled),
                "orders_error": int((sent["status"] == "error").sum()),
                "traded_usdt": traded,
                "fees_usdt": fees,
                "fee_bps_per_side": fees / traded * 1e4 if traded > 0 else None,
                "median_mainnet_half_spread_bps": float(orders["mainnet_half_spread_bps"].median()),
                "median_testnet_slippage_bps": float(filled["slippage_bps_vs_testnet_mid"].median()) if len(filled) else None,
                "bars_traded": int(sent["bar"].nunique()),
                "turnover_by_bar": [
                    {"bar": bar, "orders": int(r.orders), "errors": int(r.errors), "turnover": float(r.traded) / cfg.total_capital_usdt}
                    for bar, r in per_bar.tail(72).iterrows()
                ],
            }

    skipped = _read_csv(cfg.execution_dir / "skipped.csv")
    if len(skipped):
        last = skipped[skipped["bar"] == skipped["bar"].iloc[-1]]
        data["skipped"] = last[["symbol", "reason", "target_weight"]].to_dict("records")

    # Universes: research ones and their testnet-tradeable variants.
    universes = []
    membership_dir = cfg.data_dir / "membership"
    for name in cfg.universe_names():
        entry: dict[str, Any] = {"name": name, "group": "testnet" if is_testnet_universe(name) else "research"}
        path = membership_dir / f"{name}.parquet"
        base_path = membership_dir / f"{base_universe(name)}.parquet"
        if path.exists():
            row = pd.read_parquet(path).iloc[-1]
            members = set(row.index[row])
            entry["members"] = len(members)
            if is_testnet_universe(name) and base_path.exists():
                base_row = pd.read_parquet(base_path).iloc[-1]
                base_members = set(base_row.index[base_row])
                entry["research_members"] = len(base_members)
                entry["not_on_testnet"] = sorted(base_members - members)
                entry["substitutes"] = sorted(members - base_members)
        universes.append(entry)
    data["universes"] = universes

    # Bars recorded in real time, per universe. Everything else was backfilled.
    realtime = _read_csv(cfg.books_dir / "realtime_bars.csv")
    data["realtime"] = {}
    if len(realtime):
        stamps = pd.to_datetime(realtime["bar"], utc=True)
        for name, group in stamps.groupby(realtime["universe"]):
            data["realtime"][name] = sorted({int(t.timestamp()) for t in group})

    metrics = _read_csv(cfg.reports_dir / "shadow_metrics.csv")
    data["shadow_metrics"] = metrics.to_dict("records") if len(metrics) else []

    # Cumulative (additive) shadow returns on one shared time axis.
    curves: dict[str, dict[str, list]] = {}
    index: pd.DatetimeIndex | None = None
    frames = {}
    for key in cfg.book_keys():
        path = cfg.books_dir / book_slug(key) / "shadow_returns.csv"
        if path.exists():
            frame = pd.read_csv(path, index_col="timestamp", parse_dates=True)
            frames[key] = frame
            index = frame.index if index is None else index.union(frame.index)
    if index is not None:
        for key, frame in frames.items():
            cum = frame.reindex(index).fillna(0.0).cumsum()
            curves[key] = {s: [round(float(v), 5) for v in cum[s]] for s in SCENARIOS if s in cum}
        data["shadow_times"] = [int(t.timestamp()) for t in index]
    data["shadow_curves"] = curves
    return _clean(data)


def _position_rows(held: dict[str, float], target: pd.Series) -> list[dict]:
    """Held vs target notional per symbol, largest first."""
    target = target[target.abs() > 1e-9] if len(target) else target
    rows = []
    for symbol in sorted(set(held) | set(target.index)):
        h = float(held.get(symbol, 0.0))
        t = float(target.get(symbol, 0.0)) if len(target) else 0.0
        if abs(h) > 1e-9 or abs(t) > 1e-9:
            rows.append({"symbol": symbol, "held_usdt": h, "target_usdt": t})
    rows.sort(key=lambda r: -max(abs(r["held_usdt"]), abs(r["target_usdt"])))
    return rows


def write_dashboard(cfg: PaperConfig) -> Path:
    """Write ``data.json`` and the page. Returns the dashboard folder."""
    folder = cfg.root / "dashboard"
    folder.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(folder / "data.json", json.dumps(build_data(cfg), allow_nan=False).encode("utf-8"))
    shutil.copyfile(PAGE, folder / "index.html")
    return folder
