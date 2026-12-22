"""Request pacing against Binance: weight budget, page sizes, 429 and 418 handling."""

from __future__ import annotations

import time

import pytest

from shared.data.crypto_universe.config import Config
from paper_trading.market_data import RateLimitBan, ThrottledClient, WeightBudget, kline_limit, request_weight


class FakeResponse:
    def __init__(self, status: int, payload=None, headers=None) -> None:
        self.status_code, self._payload, self.headers = status, payload, headers or {}

    def json(self):
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise AssertionError(f"unexpected HTTP {self.status_code}")


class FakeSession:
    def __init__(self, responses) -> None:
        self.responses, self.calls = list(responses), 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return self.responses.pop(0)


def _client(responses, budget=None) -> tuple[ThrottledClient, FakeSession]:
    client = ThrottledClient(Config(use_futures=True, retry_backoff_seconds=0.0), budget or WeightBudget(10_000))
    client._session = FakeSession(responses)
    return client, client._session


def test_weights_and_page_sizes_match_the_exchange_tiers():
    assert [request_weight("/klines", {"limit": n}) for n in (12, 99, 100, 499, 500, 1000)] == [1, 1, 2, 2, 5, 5]
    assert request_weight("/ticker/bookTicker", None) == 5 and request_weight("/time", None) == 1
    assert [kline_limit(n) for n in (1, 12, 99, 100, 499, 500, 30_000)] == [99, 99, 99, 499, 499, 1000, 1000]


def test_budget_blocks_until_the_window_frees_up(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + s))
    budget = WeightBudget(10)
    budget.acquire(5)
    budget.acquire(5)
    start = clock["t"]
    budget.acquire(5)  # over budget: must wait for the first two to age out
    assert clock["t"] - start >= 60.0


def test_418_raises_at_once_and_blocks_later_requests(tmp_path):
    budget = WeightBudget(10_000, tmp_path / "ban")
    client, session = _client([FakeResponse(418, headers={"Retry-After": "2879"})], budget)
    with pytest.raises(RateLimitBan):
        client._get("/time")
    assert session.calls == 1
    with pytest.raises(RateLimitBan):  # no request is even attempted while banned
        client._get("/time")
    assert session.calls == 1
    # a new process reads the stored ban and also refuses
    with pytest.raises(RateLimitBan):
        WeightBudget(10_000, tmp_path / "ban").acquire(1)


def test_expired_ban_file_is_ignored(tmp_path):
    (tmp_path / "ban").write_text(str(time.time() - 5))
    WeightBudget(10_000, tmp_path / "ban").acquire(1)


def test_429_pauses_then_retries(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + s))
    client, session = _client([FakeResponse(429, headers={"Retry-After": "7"}), FakeResponse(200, {"serverTime": 1})])
    assert client._get("/time") == {"serverTime": 1}
    assert session.calls == 2 and clock["t"] >= 7.0


def test_repeated_429_becomes_a_ban(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + s))
    client, session = _client([FakeResponse(429, headers={"Retry-After": "1"})] * 3)
    with pytest.raises(RateLimitBan):
        client._get("/time")
    assert session.calls == 3
