"""Orchestration: bootstrap, the hourly cycle, parity checks, reporting, flatten."""

from __future__ import annotations

import logging
from decimal import Decimal
from pathlib import Path

import pandas as pd

from quantcards.allocation.mvo import MVOConfig
from . import universe as live_universe
from .config import TESTNET_SUFFIX, PaperConfig, base_universe, book_slug
from .ledger import HOUSE, Book, Ledger
from .execution import client_order_id, coverage as untradeable_share, neutralize_tradeable, plan_orders
from .market_data import FIVE_MIN, ONE_HOUR, LiveMatrixStore, MarketData, build_hourly_matrices, latest_bar_coverage
from .risk import pre_trade_violations, pre_trade_warnings
from .secrets import load_credentials
from .shadow import run_shadow_books
from .signals import build_universe_books, load_pool, pool_fingerprint, required_leaves
from .state import RunLock, append_csv, append_frozen_rows, read_json, write_json

logger = logging.getLogger(__name__)

MAX_ORDER_DELAY = pd.Timedelta(minutes=20)
FUNDING_SYNC_EVERY = pd.Timedelta(hours=4)


def setup_logging(cfg: PaperConfig) -> None:
    cfg.ensure_dirs()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)
    for handler in (logging.StreamHandler(), logging.FileHandler(cfg.logs_dir / "paper_trade.log", encoding="utf-8")):
        handler.setFormatter(fmt)
        root.addHandler(handler)
    # Per-rebalance chatter from the research modules is not useful every hour.
    logging.getLogger("quantcards.allocation.mvo").setLevel(logging.WARNING)
    logging.getLogger("crypto_universe").setLevel(logging.WARNING)


def _state_path(cfg: PaperConfig) -> Path:
    return cfg.state_dir / "state.json"


def _mvo_config(cfg: PaperConfig) -> MVOConfig:
    return MVOConfig(
        lookback_hours=cfg.mvo_lookback_hours,
        rebalance_hours=cfg.mvo_rebalance_hours,
        max_weight=cfg.mvo_max_weight,
    )


def _membership_dir(cfg: PaperConfig) -> Path:
    return cfg.data_dir / "membership"


# --------------------------------------------------------------------------- #
# Universe
# --------------------------------------------------------------------------- #
def refresh_universe(cfg: PaperConfig, md: MarketData, now: pd.Timestamp) -> list[str]:
    """Recompute membership through the current month. Returns the symbols to keep synced."""
    splice = pd.Timestamp(cfg.data_start, tz="UTC")
    research = live_universe.research_daily_dollar_volume(cfg.research_cache_dir)
    trading = md.trading_symbols()
    logger.info("universe refresh: fetching daily volume for %d trading symbols", len(trading))
    approx = md.daily_quote_volume(trading, splice, now)
    approx.to_parquet(cfg.data_dir / "daily_quote_volume.parquet", engine="pyarrow")

    def members_since_splice(membership: dict[str, pd.DataFrame]) -> set[str]:
        out: set[str] = set()
        for table in membership.values():
            recent = table.loc[table.index >= splice.floor("D")]
            out |= set(recent.columns[recent.any(axis=0)])
        return out

    listed = _testnet_listing(cfg)

    def build_all(dv: pd.DataFrame) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame]]:
        research_tables = live_universe.build_membership(dv, now)
        testnet_tables = live_universe.build_membership(dv, now, allowed=listed, suffix=TESTNET_SUFFIX) if listed else {}
        return research_tables, testnet_tables

    prelim_dv = live_universe.splice_daily_volume(research, approx, None, splice)
    symbols = set(live_universe.candidate_symbols(prelim_dv, splice, now, cfg.candidate_rank))
    for tables in build_all(prelim_dv):
        symbols |= members_since_splice(tables)

    research_tables: dict[str, pd.DataFrame] = {}
    testnet_tables: dict[str, pd.DataFrame] = {}
    for attempt in range(3):
        todo = sorted(symbols)
        logger.info("universe refresh: syncing 5m klines for %d symbols (pass %d)", len(todo), attempt + 1)
        md.sync(todo, now)
        exact = live_universe.exact_daily_dollar_volume(md.load(todo, now), before=now)
        dv = live_universe.splice_daily_volume(research, approx, exact, splice)
        research_tables, testnet_tables = build_all(dv)
        missing = (members_since_splice(research_tables) | members_since_splice(testnet_tables)) - symbols
        if not missing:
            break
        symbols |= missing
    else:
        raise RuntimeError("universe membership did not stabilise after 3 passes")

    check = live_universe.compare_with_research(research_tables, cfg.research_cache_dir)
    write_json(cfg.state_dir / "universe_check.json", check)
    bad = [name for name, r in check.items() if not r.get("recent_months_match", False)]
    if bad:
        raise RuntimeError(f"recomputed membership disagrees with research for {bad}; see state/universe_check.json")
    membership = {**research_tables, **testnet_tables}
    absent = sorted(set(cfg.universe_names()) - set(membership))
    if absent:
        raise RuntimeError(f"no membership could be built for {absent} (is the testnet symbol list available?)")
    live_universe.save_membership(membership, _membership_dir(cfg))
    for name, table in membership.items():
        logger.info("%s: %d members in %s", name, int(table.iloc[-1].sum()), table.index[-1].date())
    return sorted(symbols)


# --------------------------------------------------------------------------- #
# Books
# --------------------------------------------------------------------------- #
def _testnet_listing(cfg: PaperConfig) -> set[str]:
    """Symbols the testnet lists, refreshed from the exchange; falls back to the stored list."""
    path = cfg.data_dir / "testnet_symbols.json"
    if not cfg.testnet_universes:
        return set()
    try:
        from .broker import testnet_listed_symbols

        listed = testnet_listed_symbols()
        write_json(path, listed)
    except Exception as exc:
        listed = read_json(path, [])
        logger.warning("could not refresh the testnet symbol list (%s); using %d stored symbols", exc, len(listed))
    return set(listed)


def pending_symbols(klines: dict[str, pd.DataFrame], symbols: list[str], asof: pd.Timestamp, hours: float) -> set[str]:
    """Symbols whose data is behind, but recently enough to be a failed download.

    A symbol that has been silent for longer than ``hours`` is taken to be
    halted or delisted and is left as missing data, as research would see it.
    """
    expected = asof - FIVE_MIN
    oldest = asof - pd.Timedelta(hours=hours)
    out: set[str] = set()
    for symbol in symbols:
        frame = klines.get(symbol)
        if frame is None:
            continue
        last = frame["timestamp"].iloc[-1]
        if oldest <= last < expected:
            out.add(symbol)
    return out


def prepare_data(cfg: PaperConfig, md: MarketData, symbols: list[str], now: pd.Timestamp) -> dict:
    """Sync klines and build the live matrix store, cut at the last closed hour."""
    asof = now.floor("h")
    md.sync(symbols, now)
    klines = md.load(symbols, asof)
    pending = pending_symbols(klines, symbols, asof, cfg.pending_symbol_hours)
    if pending:  # one retry for downloads that failed or returned short
        logger.warning("%d symbols are behind after sync, retrying: %s", len(pending), sorted(pending)[:8])
        md.sync(sorted(pending), now)
        klines.update(md.load(sorted(pending), asof))
        pending = pending_symbols(klines, symbols, asof, cfg.pending_symbol_hours)
    pools = {u: load_pool(cfg.pool_dir, u) for u in cfg.universes}
    matrices = build_hourly_matrices(klines, required_leaves(list(pools.values())), asof)
    membership = live_universe.load_membership(_membership_dir(cfg), tuple(cfg.universe_names()))
    return {
        "asof": asof,
        "klines": klines,
        "pending": pending,
        "membership": membership,
        "pools": pools,
        "store": LiveMatrixStore(matrices, membership),
        "close": matrices[("close", "last")],
        "quote_volume": matrices[("quote_volume", "sum")],
    }


def incomplete_members(data: dict, universe: str) -> set[str]:
    """Current members of ``universe`` whose latest data failed to download."""
    table = data["membership"][universe]
    month = data["asof"].floor("D").replace(day=1)
    rows = table.loc[table.index <= month]
    if rows.empty:
        return set()
    current = rows.iloc[-1]
    return set(current.index[current]) & data["pending"]


def universe_books(cfg: PaperConfig, data: dict, universe: str) -> dict[str, pd.DataFrame]:
    """Fresh target weights for the four books of one universe (research or testnet variant)."""
    books = build_universe_books(
        data["store"],
        data["pools"][base_universe(universe)],
        warmup_start=cfg.data_start,
        eval_start=cfg.live_start,
        end=None,
        mvo_config=_mvo_config(cfg),
        matrix_universe=universe,
        label=universe,
    )
    logger.info("%s: weights built through %s", universe, next(iter(books.values())).index[-1])
    return books


def _realtime_path(cfg: PaperConfig) -> Path:
    return cfg.books_dir / "realtime_bars.csv"


def _seed_realtime_log(cfg: PaperConfig) -> None:
    """Create the real-time bar log for books that predate it.

    Before the log existed, every cycle wrote one row to ``equity.csv`` and
    recorded all research universes, so those bars are the real-time ones.
    """
    path = _realtime_path(cfg)
    equity = cfg.execution_dir / "equity.csv"
    if path.exists() or not equity.exists():
        return
    bars = pd.read_csv(equity)[["bar", "time"]].drop_duplicates("bar")
    append_csv(
        path,
        [{"bar": r.bar, "universe": u, "computed_at": r.time} for r in bars.itertuples() for u in cfg.universes],
    )


def _check_fingerprint(cfg: PaperConfig, state: dict) -> None:
    current = pool_fingerprint(cfg.pool_dir, cfg.universes)
    stored = state.get("pool_fingerprint")
    if stored is None:
        state["pool_fingerprint"] = current
    elif stored != current:
        changed = sorted(k for k in current if stored.get(k) != current[k])
        raise RuntimeError(f"alpha pool files changed since bootstrap: {changed}")


# --------------------------------------------------------------------------- #
# Hourly cycle
# --------------------------------------------------------------------------- #
def bootstrap(cfg: PaperConfig) -> None:
    """One-time setup: universe membership, kline history, pool fingerprint."""
    cfg.ensure_dirs()
    with RunLock(cfg.state_dir / "run.lock"):
        md = MarketData(cfg)
        now = md.server_now()
        state = read_json(_state_path(cfg), {})
        _check_fingerprint(cfg, state)
        state["symbols"] = refresh_universe(cfg, md, now)
        state["membership_month"] = str(now.floor("D").replace(day=1).date())
        write_json(_state_path(cfg), state)
    logger.info("bootstrap complete: %d symbols tracked", len(state["symbols"]))


def run_cycle(cfg: PaperConfig, *, live: bool = False) -> dict:
    """One hourly cycle. With ``live=False`` orders are planned and logged, not sent."""
    cfg.ensure_dirs()
    with RunLock(cfg.state_dir / "run.lock"):
        state = read_json(_state_path(cfg), {})
        if "symbols" not in state:
            raise RuntimeError("not bootstrapped: run `python scripts/paper_trading/paper_trade.py bootstrap` first")
        _check_fingerprint(cfg, state)
        md = MarketData(cfg)
        now = md.server_now()

        month = str(now.floor("D").replace(day=1).date())
        have = {p.stem for p in _membership_dir(cfg).glob("*.parquet")}
        if state.get("membership_month") != month or not set(cfg.universe_names()) <= have:
            logger.info("refreshing universe membership for %s", month)
            state["symbols"] = refresh_universe(cfg, md, now)
            state["membership_month"] = month
            write_json(_state_path(cfg), state)

        data = prepare_data(cfg, md, state["symbols"], now)
        asof: pd.Timestamp = data["asof"]
        expected_bar = asof - ONE_HOUR
        state.setdefault("first_cycle_bar", str(expected_bar))
        _seed_realtime_log(cfg)

        # The executed books' universes go first so orders are not delayed by
        # the other universes' books. Orders go out once all of them are built.
        executed = cfg.executed_universes
        order = executed + [u for u in cfg.universe_names() if u not in executed]
        frozen: dict[str, pd.DataFrame] = {}
        outcome: dict = {"bar": str(expected_bar), "live": live, "orders_planned": 0, "orders_sent": 0, "violations": []}
        deferred: list[str] = []
        for i, universe in enumerate(order):
            behind = incomplete_members(data, universe)
            if behind:
                # Recording weights computed without these symbols would freeze a
                # wrong row for good. Skip the universe; the next cycle backfills it.
                logger.warning("%s not recorded this cycle: data behind for %s", universe, sorted(behind))
                deferred.append(universe)
                for key in cfg.book_keys():
                    path = cfg.books_dir / book_slug(key) / "weights.parquet"
                    if key.split("|")[0] == universe and path.exists():
                        frozen[key] = pd.read_parquet(path, engine="pyarrow")
            else:
                on_time = False
                for key, weights in universe_books(cfg, data, universe).items():
                    frozen[key] = append_frozen_rows(cfg.books_dir / book_slug(key) / "weights.parquet", weights)
                    on_time = frozen[key].index[-1] == expected_bar
                if on_time:
                    append_csv(_realtime_path(cfg), [{"bar": expected_bar, "universe": universe, "computed_at": now}])
            if i == len(executed) - 1:
                try:
                    targets = {b: frozen[b] for b in cfg.executed_books if b in frozen}
                    outcome = _execute(cfg, state, targets, data["klines"], asof, md.server_now(), md, live=live)
                except Exception as exc:
                    # A testnet outage must not stop the other books from being recorded.
                    logger.exception("execution failed; continuing with the remaining books")
                    outcome["violations"] = [f"execution error: {str(exc)[:200]}"]
                write_json(_state_path(cfg), state)
        outcome["deferred_universes"] = deferred

        last_funding = state.get("last_funding_sync")
        held = sorted({s for w in frozen.values() for s in w.columns})
        if last_funding is None or now - pd.Timestamp(last_funding) > FUNDING_SYNC_EVERY:
            funding = md.sync_funding(held, now)
            state["last_funding_sync"] = str(now)
        else:
            path = cfg.data_dir / "funding.parquet"
            funding = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["symbol", "funding_time", "funding_rate"])
        summary = run_shadow_books(cfg, frozen, data["close"], data["quote_volume"], funding)

        state["last_cycle_bar"] = str(expected_bar)
        write_json(_state_path(cfg), state)
        outcome["shadow_rows"] = len(summary)
        return outcome


def _ledger_path(cfg: PaperConfig) -> Path:
    return cfg.execution_dir / "ledger.json"


def _seed_ledger(cfg: PaperConfig, positions: dict, prices: dict[str, float], margin_balance: float, bar: pd.Timestamp, now: pd.Timestamp) -> Ledger:
    """Start the ledger from the account as it stands.

    Positions already open go to the house at the mark price. The house has a
    target of zero, so in the same cycle it hands them to the books that want
    them, internally at the mark price; every book starts at 0 PnL.
    """
    ledger = Ledger(started_bar=str(bar), start_margin_balance=margin_balance, last_funding_ms=int(now.timestamp() * 1000))
    ledger.ensure(list(cfg.executed_books))
    owner = HOUSE
    for symbol, qty in positions.items():
        price = prices.get(symbol, 0.0)
        if qty and price > 0:
            ledger.books[owner].trade(symbol, float(qty), price)
    for book in ledger.books.values():  # opening positions are not trading activity
        book.traded = 0.0
    logger.info("ledger started at bar %s; %d open positions assigned to %s", bar, len(positions), owner)
    return ledger


def _execute(
    cfg: PaperConfig,
    state: dict,
    targets: dict[str, pd.DataFrame],
    klines: dict[str, pd.DataFrame],
    asof: pd.Timestamp,
    now: pd.Timestamp,
    md: MarketData,
    *,
    live: bool,
) -> dict:
    """Net the executed books' targets into one set of orders, send them, and book each book's share."""
    expected_bar = asof - ONE_HOUR
    outcome: dict = {"bar": str(expected_bar), "live": live, "orders_planned": 0, "orders_sent": 0, "violations": []}

    if not cfg.secret_file.exists():
        logger.info("no testnet credentials at %s: shadow books only", cfg.secret_file)
        outcome["violations"] = ["no credentials"]
        return outcome
    if state.get("last_executed_bar") == str(expected_bar):
        logger.info("bar %s already executed: no orders", expected_bar)
        outcome["violations"] = ["already executed"]
        return outcome

    from .broker import BinanceFuturesTestnetBroker

    broker = BinanceFuturesTestnetBroker(load_credentials(cfg.secret_file))
    account = broker.account()
    peak = max(float(state.get("peak_margin_balance", 0.0)), account["margin_balance"])
    state["peak_margin_balance"] = peak

    rules = broker.symbol_rules()
    prices = broker.mark_prices()
    positions = broker.positions()
    tradeable = {s for s in rules if prices.get(s, 0.0) > 0}

    # Each book drops what the testnet cannot trade and is rescaled to neutral.
    book_weights: dict[str, pd.Series] = {}
    book_info: dict[str, dict] = {}
    raw_symbols: set[str] = set()
    for book, frame in targets.items():
        raw = frame.iloc[-1].dropna()
        raw = raw[raw != 0]
        raw_symbols |= set(raw.index)
        weights, dropped_share = neutralize_tradeable(raw, tradeable)
        dropped = sorted(set(raw.index) - tradeable)
        if dropped:
            logger.info("%s: rescaled to neutral without %s (%.1f%% of gross weight)", book, dropped, dropped_share * 100)
        for w in pre_trade_warnings(cfg, weights):
            logger.warning("%s: %s", book, w)
        book_weights[book] = weights
        book_info[book] = {
            "bar": str(frame.index[-1]),
            "dropped_symbols": dropped,
            "dropped_share": dropped_share,
            "weights": {s: float(v) for s, v in weights.items()},
        }

    total_capital = cfg.total_capital_usdt
    combined = pd.Series(dtype="float64")
    for weights in book_weights.values():
        combined = combined.add(weights * cfg.capital_usdt, fill_value=0.0)
    combined = combined / total_capital
    write_json(
        cfg.execution_dir / "last_target.json",
        {
            "bar": str(expected_bar),
            "capital_per_book": cfg.capital_usdt,
            "books": book_info,
            "combined": {s: float(v) for s, v in combined.items()},
        },
    )

    target_bar = min((frame.index[-1] for frame in targets.values()), default=None)
    violations = pre_trade_violations(
        cfg,
        combined,
        target_bar=target_bar,
        expected_bar=expected_bar,
        coverage=latest_bar_coverage(klines, sorted(raw_symbols), asof),
        margin_balance=account["margin_balance"],
        peak_margin_balance=peak,
    )
    missing = [b for b in cfg.executed_books if b not in targets]
    if missing:
        violations.append(f"no weights for {missing}")
    if now - asof > MAX_ORDER_DELAY:
        violations.append(f"cycle started {now - asof} after the hour, later than {MAX_ORDER_DELAY}")
    if not broker.is_one_way_mode():
        violations.append("testnet account is in hedge mode; one-way mode is required")

    orders, skipped = plan_orders(
        combined,
        positions,
        prices,
        rules,
        capital=total_capital,
        band_usdt=cfg.no_trade_band_usdt,
        max_order_notional=cfg.max_order_notional_usdt,
    )
    outcome.update(
        orders_planned=len(orders),
        violations=violations,
        books=len(book_weights),
        untradeable=untradeable_share(combined, skipped),
    )
    send = live and not violations
    for v in violations:
        logger.warning("pre-trade check failed: %s", v)
    logger.info(
        "bar %s: %d books netted into %d orders, %d symbols skipped, %s",
        expected_bar, len(book_weights), len(orders), len(skipped), "sending" if send else "not sending",
    )
    append_csv(cfg.execution_dir / "skipped.csv", [{"bar": expected_bar, **row} for row in skipped])

    ledger: Ledger | None = None
    if send:
        ledger = Ledger.load(_ledger_path(cfg)) or _seed_ledger(cfg, positions, prices, account["margin_balance"], expected_bar, now)
        ledger.ensure(list(cfg.executed_books))
        try:
            events = broker.funding_income(ledger.last_funding_ms)
        except Exception as exc:
            events = []
            logger.warning("funding history unavailable this cycle: %s", exc)
        for symbol, amount, stamp in events:  # positions held since the last cycle earned these
            ledger.apply_funding(symbol, amount)
            ledger.last_funding_ms = max(ledger.last_funding_ms, stamp + 1)
        for symbol, diff in ledger.reconcile(positions, prices).items():
            logger.warning("ledger differed from the account in %s by %s; difference assigned to the house", symbol, diff)

    testnet_book = broker.book_tickers() if orders else {}
    mainnet_book = md.book_tickers() if orders else {}

    def mid(book: dict, symbol: str) -> float:
        bid, ask = book.get(symbol, (float("nan"), float("nan")))
        return (bid + ask) / 2.0 if bid > 0 and ask > 0 else float("nan")

    rows = []
    fills: dict[str, tuple[float, float, float]] = {}
    for order in orders:
        sign = 1.0 if order.side == "BUY" else -1.0
        t_mid, m_mid = mid(testnet_book, order.symbol), mid(mainnet_book, order.symbol)
        row = {
            "bar": expected_bar,
            "decision_time": now,
            "sent": send,
            **order.to_row(),
            "testnet_mid": t_mid,
            "mainnet_mid": m_mid,
            "mainnet_half_spread_bps": _half_spread_bps(mainnet_book.get(order.symbol)),
            "testnet_half_spread_bps": _half_spread_bps(testnet_book.get(order.symbol)),
            "status": "planned",
            "order_id": "",
            "executed_qty": 0.0,
            "avg_price": float("nan"),
            "fee_usdt": float("nan"),
            "slippage_bps_vs_testnet_mid": float("nan"),
            "error": "",
        }
        if send:
            try:
                sent = broker.market_order(order, client_order_id(expected_bar, order.symbol))
            except Exception as exc:  # one rejected order must not stop the rest
                row.update(status="error", error=str(exc)[:300])
                logger.warning("order failed for %s: %s", order.symbol, exc)
            else:
                outcome["orders_sent"] += 1
                row.update(status=sent["status"], order_id=sent["order_id"], executed_qty=sent["executed_qty"])
                try:  # the order is live either way; a failed lookup only leaves fill fields empty
                    fill = broker.order_fills(order.symbol, sent["order_id"], expected_qty=sent["executed_qty"])
                    if fill["executed_qty"] > 0:
                        row.update(executed_qty=fill["executed_qty"], avg_price=fill["avg_price"], fee_usdt=fill["fee_usdt"])
                        fills[order.symbol] = (sign * fill["executed_qty"], fill["avg_price"], fill["fee_usdt"])
                    elif sent["executed_qty"] > 0:
                        row["error"] = "filled, but trade details not available yet"
                        logger.warning("%s filled but its trades were not visible; the ledger will reconcile it", order.symbol)
                        if t_mid == t_mid:
                            row["slippage_bps_vs_testnet_mid"] = sign * (fill["avg_price"] / t_mid - 1.0) * 1e4
                except Exception as exc:
                    row["error"] = f"fill lookup failed: {str(exc)[:250]}"
                    logger.warning("fill lookup failed for %s: %s", order.symbol, exc)
        rows.append(row)
    append_csv(cfg.execution_dir / "orders.csv", rows)

    if send:
        state["last_executed_bar"] = str(expected_bar)
        assert ledger is not None
        # Every book moves toward its own target and the netted fills are shared
        # out. Books no longer executed, and the house, have a target of 0, so
        # whatever they hold passes to the books that want it.
        names = list(dict.fromkeys([*cfg.executed_books, *ledger.books]))
        symbols = set(fills) | {s for n in names for s in ledger.books.get(n, Book()).qty}
        for weights in book_weights.values():
            symbols |= set(weights.index)
        for symbol in sorted(symbols):
            ref = prices.get(symbol, 0.0)
            if ref <= 0:
                continue
            deltas = {}
            for name in names:
                want = float(book_weights[name].get(symbol, 0.0)) * cfg.capital_usdt / ref if name in book_weights else 0.0
                deltas[name] = want - ledger.books[name].qty.get(symbol, 0.0)
            executed, price, fee = fills.get(symbol, (0.0, float("nan"), 0.0))
            ledger.allocate(symbol, deltas, executed, price, fee, ref)

        positions = broker.positions()
        account = broker.account()
        prices = broker.mark_prices()
        for symbol, diff in ledger.reconcile(positions, prices).items():
            logger.warning("after trading, ledger differed from the account in %s by %s; assigned to the house", symbol, diff)
        ledger.record_marks(prices)
        ledger.save(_ledger_path(cfg))
        book_rows = []
        for name, book in ledger.books.items():
            gross, net = book.exposure(prices)
            book_rows.append(
                {
                    "bar": expected_bar, "time": now, "book": name, "pnl": book.pnl(prices), "gross": gross, "net": net,
                    "positions": len(book.qty), "fees": book.fees, "funding": book.funding,
                    "traded": book.traded, "crossed": book.crossed,
                }
            )
        book_rows.append(
            {
                "bar": expected_bar, "time": now, "book": "account", "pnl": account["margin_balance"] - ledger.start_margin_balance,
                "gross": sum(abs(float(q)) * prices.get(s, 0.0) for s, q in positions.items()),
                "net": sum(float(q) * prices.get(s, 0.0) for s, q in positions.items()),
                "positions": len(positions), "fees": float("nan"), "funding": float("nan"), "traded": float("nan"), "crossed": float("nan"),
            }
        )
        append_csv(cfg.execution_dir / "book_equity.csv", book_rows)

    gross = sum(abs(float(q)) * prices.get(s, 0.0) for s, q in positions.items())
    net = sum(float(q) * prices.get(s, 0.0) for s, q in positions.items())
    append_csv(
        cfg.execution_dir / "equity.csv",
        [{"bar": expected_bar, "time": now, "live": send, **account, "gross_notional": gross, "net_notional": net, "positions": len(positions)}],
    )
    append_csv(
        cfg.execution_dir / "positions.csv",
        [
            {"bar": expected_bar, "symbol": s, "quantity": str(q), "mark_price": prices.get(s), "notional": float(q) * prices.get(s, 0.0)}
            for s, q in sorted(positions.items())
        ],
    )
    return outcome


def _half_spread_bps(quote: tuple[float, float] | None) -> float:
    if not quote or quote[0] <= 0 or quote[1] <= 0:
        return float("nan")
    bid, ask = quote
    return (ask - bid) / (ask + bid) * 1e4


def flatten(cfg: PaperConfig, *, live: bool = False) -> int:
    """Close every testnet position. Returns the number of orders planned."""
    from .broker import BinanceFuturesTestnetBroker

    broker = BinanceFuturesTestnetBroker(load_credentials(cfg.secret_file))
    positions = broker.positions()
    prices = broker.mark_prices()
    orders, _ = plan_orders(pd.Series(dtype="float64"), positions, prices, broker.symbol_rules(), capital=cfg.total_capital_usdt)
    stamp = pd.Timestamp.now(tz="UTC")
    fills: dict[str, tuple[float, float, float]] = {}
    for order in orders:
        logger.info("flatten %s %s %s", order.side, order.quantity, order.symbol)
        if live:
            try:
                sent = broker.market_order(order, f"qcflat{stamp.strftime('%y%m%d%H%M%S')}{order.symbol}"[:36])
                fill = broker.order_fills(order.symbol, sent["order_id"])
                if fill["executed_qty"] > 0:
                    sign = 1.0 if order.side == "BUY" else -1.0
                    fills[order.symbol] = (sign * fill["executed_qty"], fill["avg_price"], fill["fee_usdt"])
            except Exception as exc:
                logger.warning("flatten failed for %s: %s", order.symbol, exc)
    if live:
        ledger = Ledger.load(_ledger_path(cfg))
        if ledger is not None:  # every book is closed out at the flatten fills
            for symbol in sorted({s for b in ledger.books.values() for s in b.qty}):
                deltas = {n: -b.qty.get(symbol, 0.0) for n, b in ledger.books.items() if n != HOUSE}
                executed, price, fee = fills.get(symbol, (0.0, float("nan"), 0.0))
                ledger.allocate(symbol, deltas, executed, price, fee, prices.get(symbol, 0.0))
            remaining = broker.positions()
            ledger.reconcile(remaining, broker.mark_prices())
            ledger.save(_ledger_path(cfg))
        left = {s: q for s, q in broker.positions().items() if q != Decimal(0)}
        logger.info("positions remaining after flatten: %d", len(left))
    return len(orders)


# --------------------------------------------------------------------------- #
# Parity
# --------------------------------------------------------------------------- #
def signal_parity(cfg: PaperConfig, universes: tuple[str, ...] | None = None) -> pd.DataFrame:
    """Rebuild the published test-period weights and compare with the saved artifacts."""
    from shared.data import MatrixStore
    from shared.paths import MVO_6BPS_DIR, REALISTIC_COSTS_DIR

    from .config import book_key

    store = MatrixStore()
    ew_dir = REALISTIC_COSTS_DIR / "weights"
    mvo_dir = MVO_6BPS_DIR
    rows = []
    for universe in universes or cfg.universes:
        pool = load_pool(cfg.pool_dir, universe)
        books = build_universe_books(
            store,
            pool,
            warmup_start="2026-03-01",
            eval_start="2026-04-01",
            end="2026-09-29",
            mvo_config=_mvo_config(cfg),
            split_at_eval_start=True,
        )
        refs = {
            book_key(universe, "Alpha Pool", "Equal Weight"): ew_dir / f"{universe}_Alpha_Pool_EW.parquet",
            book_key(universe, "Qualified Alphas", "Equal Weight"): ew_dir / f"{universe}_Qualified_Alphas_EW.parquet",
            book_key(universe, "Alpha Pool", "MVO"): mvo_dir / universe / "portfolio_target_weights_pool.parquet",
            book_key(universe, "Qualified Alphas", "MVO"): mvo_dir / universe / "portfolio_target_weights_qual.parquet",
        }
        for key, path in refs.items():
            ref, got = pd.read_parquet(path), books[key]
            aligned = ref.index.equals(got.index) and list(ref.columns) == list(got.columns)
            max_diff = float((got - ref).abs().max().max()) if aligned else float("nan")
            nan_equal = bool((got.isna().to_numpy() == ref.isna().to_numpy()).all()) if aligned else False
            rows.append({"book": key, "aligned": aligned, "nan_pattern_equal": nan_equal, "max_abs_diff": max_diff,
                         "match": aligned and nan_equal and max_diff <= 1e-12})
            logger.info("parity %s: match=%s max_abs_diff=%s", key, rows[-1]["match"], max_diff)
    table = pd.DataFrame(rows)
    cfg.reports_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(cfg.reports_dir / "signal_parity.csv", index=False)
    return table


def data_parity(cfg: PaperConfig, start: str = "2026-09-23", end: str = "2026-09-29") -> pd.DataFrame:
    """Compare live-built 1h matrices with the research cache on the overlap window.

    The window starts after the 20-day feature warm-up from ``data_start``.
    Only cached research matrices are read; nothing is built or written there.
    """
    md = MarketData(cfg)
    state = read_json(_state_path(cfg), {})
    symbols = state.get("symbols") or md.stored_symbols()
    asof = pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)
    pools = [load_pool(cfg.pool_dir, u) for u in cfg.universes]
    leaves = required_leaves(pools)
    live = build_hourly_matrices(md.load(symbols, asof), leaves, asof)
    lo, hi = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    rows = []
    for feature, agg in sorted(leaves):
        path = cfg.research_cache_dir / f"{feature}__1h__{agg}.parquet"
        if not path.exists():
            rows.append({"leaf": f"{feature}:{agg}", "status": "no research cache"})
            continue
        ref = pd.read_parquet(path, engine="pyarrow")
        got = live[(feature, agg)]
        cols = ref.columns.intersection(got.columns)
        ref = ref.loc[(ref.index >= lo) & (ref.index <= hi), cols]
        got = got.loc[(got.index >= lo) & (got.index <= hi), cols]
        got.index = got.index.as_unit(ref.index.unit)
        got = got.reindex(ref.index)
        both = ref.notna() & got.notna()
        scale = ref.abs().where(both).max().max()
        diff = (got - ref).abs().where(both).max().max()
        rows.append(
            {
                "leaf": f"{feature}:{agg}",
                "status": "ok",
                "symbols": len(cols),
                "cells_compared": int(both.to_numpy().sum()),
                "nan_mismatch_cells": int((ref.notna() != got.notna()).to_numpy().sum()),
                "max_abs_diff": float(diff) if diff == diff else 0.0,
                "max_abs_value": float(scale) if scale == scale else 0.0,
            }
        )
    table = pd.DataFrame(rows)
    cfg.reports_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(cfg.reports_dir / "data_parity.csv", index=False)
    return table


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def write_report(cfg: PaperConfig) -> Path:
    """Markdown summary of shadow books and testnet execution."""
    state = read_json(_state_path(cfg), {})
    lines = [
        "# QuantCard paper trading report",
        "",
        f"- Generated: {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC",
        f"- Shadow books start: {cfg.live_start}; first real-time bar: {state.get('first_cycle_bar', 'n/a')}"
        " (earlier bars were backfilled on the first cycle)",
        f"- Last cycle bar: {state.get('last_cycle_bar', 'n/a')}",
        f"- Executed books ({cfg.capital_usdt:,.0f} USDT gross each): {', '.join(cfg.executed_books)}",
        "",
        "## Shadow books (mainnet prices, research cost model)",
        "",
    ]
    metrics_path = cfg.reports_dir / "shadow_metrics.csv"
    if metrics_path.exists():
        m = pd.read_csv(metrics_path)
        for scenario in ("flat_0bps", "flat_6bps", "realistic_taker", "maker_bound"):
            part = m[m["scenario"] == scenario]
            if part.empty:
                continue
            lines += [f"### {scenario}", "", "| Universe | Alpha set | Method | Bars | Net return | Sharpe | MaxDD | Hourly turnover |", "|---|---|---|---|---|---|---|---|"]
            for r in part.itertuples():
                lines.append(
                    f"| {r.universe} | {r.alpha_set} | {r.method} | {r.bars} | {r.net_return:.4f} | {r.sharpe:.2f} | {r.max_drawdown:.4f} | {r.hourly_turnover:.3f} |"
                )
            lines.append("")
    else:
        lines += ["No shadow metrics yet.", ""]

    lines += ["## Testnet execution", ""]
    orders_path = cfg.execution_dir / "orders.csv"
    if orders_path.exists():
        o = pd.read_csv(orders_path)
        sent = o[o["sent"] == True]  # noqa: E712
        filled = sent[sent["executed_qty"] > 0]
        lines += [
            f"- Orders planned: {len(o)}; sent: {len(sent)}; filled: {len(filled)}; errors: {int((sent['status'] == 'error').sum())}",
            f"- Median mainnet half-spread at decision: {o['mainnet_half_spread_bps'].median():.2f} bps"
            f" (testnet: {o['testnet_half_spread_bps'].median():.2f} bps)",
        ]
        if len(filled):
            lines.append(f"- Median testnet slippage vs testnet mid: {filled['slippage_bps_vs_testnet_mid'].median():.2f} bps")
            traded = (filled["executed_qty"] * filled["avg_price"]).sum()
            if traded > 0 and filled["fee_usdt"].notna().any():
                lines.append(f"- Fees paid: {filled['fee_usdt'].sum():.2f} USDT on {traded:,.0f} USDT traded ({filled['fee_usdt'].sum() / traded * 1e4:.2f} bps per side)")
    else:
        lines.append("No orders logged yet.")
    equity_path = cfg.execution_dir / "equity.csv"
    if equity_path.exists():
        e = pd.read_csv(equity_path)
        last = e.iloc[-1]
        lines.append(f"- Testnet margin balance: {last['margin_balance']:,.2f} USDT; gross notional {last['gross_notional']:,.0f}; positions {int(last['positions'])}")
    lines += ["", "Testnet fills come from a thin sandbox order book. Use the mainnet spread column, not testnet slippage, to judge the cost model.", ""]

    path = cfg.reports_dir / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
