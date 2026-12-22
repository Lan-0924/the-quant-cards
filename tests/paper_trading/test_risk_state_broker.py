"""Pre-trade checks, persistence helpers and the mainnet guard."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from paper_trading.broker import NotTestnetError, assert_testnet
from paper_trading.config import PaperConfig, book_key, book_slug, load_config
from paper_trading.risk import pre_trade_violations
from paper_trading.secrets import load_credentials
from paper_trading.state import RunLock, append_csv, append_frozen_rows

BAR = pd.Timestamp("2026-11-16 13:00", tz="UTC")
GOOD = pd.Series({"A": 0.25, "B": -0.25, "C": 0.25, "D": -0.25})


def _check(cfg, weights=GOOD, **kw):
    args = dict(target_bar=BAR, expected_bar=BAR, coverage=1.0, margin_balance=5_000.0, peak_margin_balance=5_000.0)
    args.update(kw)
    return pre_trade_violations(cfg, weights, **args)


def test_clean_cycle_has_no_violations(tmp_path):
    assert _check(PaperConfig(root=tmp_path)) == []


def test_kill_switch_blocks(tmp_path):
    cfg = PaperConfig(root=tmp_path)
    cfg.kill_file.parent.mkdir(parents=True)
    cfg.kill_file.write_text("stop")
    assert any("kill switch" in v for v in _check(cfg))


def test_each_limit_is_reported(tmp_path):
    cfg = PaperConfig(root=tmp_path)
    assert any("stale" in v for v in _check(cfg, target_bar=BAR - pd.Timedelta(hours=1)))
    assert any("coverage" in v for v in _check(cfg, coverage=0.5))
    assert any("gross" in v for v in _check(cfg, weights=GOOD * 2))
    assert any("empty" in v for v in _check(cfg, weights=pd.Series({"A": float("nan")})))
    assert any("exceeds" in v for v in _check(cfg, margin_balance=1_000.0, peak_margin_balance=1_000.0))
    assert any("below peak" in v for v in _check(cfg, margin_balance=3_500.0, peak_margin_balance=5_000.0))


def test_mainnet_hosts_are_refused():
    assert assert_testnet("https://testnet.binancefuture.com") == "testnet.binancefuture.com"
    for url in ("https://fapi.binance.com", "https://api.binance.com", "https://testnet.binancefuture.com.evil.io", ""):
        with pytest.raises(NotTestnetError):
            assert_testnet(url)


def test_connector_testnet_constant_passes_the_guard():
    constants = pytest.importorskip("binance_common.constants")
    assert_testnet(constants.DERIVATIVES_TRADING_USDS_FUTURES_REST_API_TESTNET_URL)
    with pytest.raises(NotTestnetError):
        assert_testnet(constants.DERIVATIVES_TRADING_USDS_FUTURES_REST_API_PROD_URL)


def test_credentials_are_hidden_and_validated(tmp_path):
    path = tmp_path / "creds"
    path.write_text(json.dumps({"key": "abc", "secret": "xyz"}))
    creds = load_credentials(path)
    assert (creds.key, creds.secret) == ("abc", "xyz")
    assert "abc" not in repr(creds) and "xyz" not in repr(creds)
    path.write_text(json.dumps({"key": "abc"}))
    with pytest.raises(ValueError):
        load_credentials(path)


def test_frozen_rows_are_never_rewritten(tmp_path):
    path = tmp_path / "w.parquet"
    idx = pd.date_range("2026-11-01", periods=3, freq="h", tz="UTC")
    first = pd.DataFrame({"A": [1.0, 2.0, 3.0]}, index=idx)
    append_frozen_rows(path, first)
    idx2 = pd.date_range("2026-11-01", periods=5, freq="h", tz="UTC")
    recomputed = pd.DataFrame({"A": [9.0] * 5, "B": [7.0] * 5}, index=idx2)
    stored = append_frozen_rows(path, recomputed)
    assert stored["A"].tolist() == [1.0, 2.0, 3.0, 9.0, 9.0]
    assert stored["B"].isna().tolist() == [True, True, True, False, False]
    again = append_frozen_rows(path, recomputed)
    assert again.equals(pd.read_parquet(path)) and len(again) == 5


def test_run_lock_is_exclusive_and_released(tmp_path):
    path = tmp_path / "run.lock"
    with RunLock(path):
        with pytest.raises(RuntimeError):
            RunLock(path).__enter__()
    assert not path.exists()
    with RunLock(path):
        pass


def test_append_csv_keeps_one_header(tmp_path):
    path = tmp_path / "t.csv"
    append_csv(path, [{"a": 1, "b": 2}])
    append_csv(path, [{"a": 3, "b": 4}])
    assert pd.read_csv(path).to_dict("list") == {"a": [1, 3], "b": [2, 4]}


def test_config_overrides_and_validation(tmp_path):
    assert book_slug(book_key("Universe50", "Alpha Pool", "Equal Weight")) == "Universe50__Alpha_Pool__Equal_Weight"
    assert len(PaperConfig(root=tmp_path).book_keys()) == 32
    (tmp_path / "config.json").write_text(json.dumps({"capital_usdt": 2500, "executed_books": ["Universe20|Qualified Alphas|MVO"]}))
    cfg = load_config(tmp_path)
    assert cfg.capital_usdt == 2500.0 and cfg.executed_books == ("Universe20|Qualified Alphas|MVO",)
    (tmp_path / "config.json").write_text(json.dumps({"executed_books": ["Universe20|Nope|MVO"]}))
    with pytest.raises(ValueError):
        load_config(tmp_path)
    (tmp_path / "config.json").write_text(json.dumps({"not_a_setting": 1}))
    with pytest.raises(ValueError):
        load_config(tmp_path)


class _FakeResponse:
    def __init__(self, data):
        self._data = data

    def data(self):
        return self._data


class _FakeApi:
    """Rejects orders with -2027 until leverage drops to 5; trades appear late."""

    def __init__(self):
        self.leverage, self.calls, self.trade_polls = 20, [], 0

    def new_order(self, **kw):
        self.calls.append(("order", self.leverage))
        if self.leverage > 5:
            raise RuntimeError("(-2027, 'Exceeded the maximum allowable position at current leverage.')")
        from types import SimpleNamespace

        return _FakeResponse(SimpleNamespace(order_id=7, status="FILLED", executed_qty="3"))

    def change_initial_leverage(self, symbol, leverage, recv_window=None):
        self.leverage = leverage
        self.calls.append(("leverage", leverage))

    def account_trade_list(self, **kw):
        from types import SimpleNamespace

        self.trade_polls += 1
        rows = [] if self.trade_polls < 3 else [SimpleNamespace(qty="3", quote_qty="30", commission="0.015")]
        return _FakeResponse(rows)


def _broker(monkeypatch):
    import paper_trading.broker as b
    from binance_sdk_derivatives_trading_usds_futures.rest_api.models import enums

    monkeypatch.setattr(b.time, "sleep", lambda s: None)
    broker = object.__new__(b.BinanceFuturesTestnetBroker)
    broker._api, broker._enums, broker._recv_window = _FakeApi(), enums, 5000
    return broker


def test_position_size_rejection_lowers_leverage_and_retries(monkeypatch):
    pytest.importorskip("binance_sdk_derivatives_trading_usds_futures")
    from decimal import Decimal

    from paper_trading.execution import PlannedOrder

    broker = _broker(monkeypatch)
    order = PlannedOrder("METUSDT", "BUY", Decimal("3"), False, 10.0, 30.0, 0.1, Decimal("3"), Decimal("0"))
    result = broker.market_order(order, "cid")
    assert result["executed_qty"] == 3.0
    assert broker._api.calls == [("order", 20), ("leverage", 10), ("order", 10), ("leverage", 5), ("order", 5)]


def test_fill_lookup_waits_for_late_trades(monkeypatch):
    pytest.importorskip("binance_sdk_derivatives_trading_usds_futures")
    broker = _broker(monkeypatch)
    fill = broker.order_fills("METUSDT", 7, expected_qty=3.0)
    assert fill["executed_qty"] == 3.0 and fill["avg_price"] == 10.0 and fill["fee_usdt"] == 0.015
    assert broker._api.trade_polls == 3


def test_leverage_levels_the_symbol_does_not_offer_are_skipped(monkeypatch):
    pytest.importorskip("binance_sdk_derivatives_trading_usds_futures")
    from decimal import Decimal

    from paper_trading.execution import PlannedOrder

    broker = _broker(monkeypatch)
    real_change = broker._api.change_initial_leverage

    def change(symbol, leverage, recv_window=None):
        if leverage > 5:
            raise RuntimeError(f"(-4028, 'Leverage {leverage} is not valid')")
        real_change(symbol, leverage, recv_window)

    broker._api.change_initial_leverage = change
    order = PlannedOrder("XPLUSDT", "SELL", Decimal("3"), False, 10.0, 30.0, -0.1, Decimal("-3"), Decimal("0"))
    assert broker.market_order(order, "cid")["executed_qty"] == 3.0
    assert broker._api.calls == [("order", 20), ("leverage", 5), ("order", 5)]
