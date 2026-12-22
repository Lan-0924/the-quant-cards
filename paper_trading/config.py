"""Configuration for the paper trading layer."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

from shared.paths import ALPHA_POOL_DIR, MATRIX_CACHE_DIR, PAPER_TRADING_DIR, PROJECT_ROOT, SECRET_DIR

REPO_ROOT = PROJECT_ROOT  # backwards-compatible alias

UNIVERSES: tuple[str, ...] = ("Universe20", "Universe50", "Universe80", "Universe100")
ALPHA_SETS: tuple[str, ...] = ("Alpha Pool", "Qualified Alphas")
METHODS: tuple[str, ...] = ("Equal Weight", "MVO")


TESTNET_SUFFIX = "_testnet"


def testnet_universe(universe: str) -> str:
    """Name of the testnet-tradeable variant of a research universe."""
    return universe + TESTNET_SUFFIX


def base_universe(name: str) -> str:
    """Research universe (and alpha pool) a universe name is built from."""
    return name.removesuffix(TESTNET_SUFFIX)


def is_testnet_universe(name: str) -> bool:
    return name.endswith(TESTNET_SUFFIX)


def book_key(universe: str, alpha_set: str, method: str) -> str:
    """Canonical book identifier, e.g. ``"Universe50|Alpha Pool|Equal Weight"``."""
    return f"{universe}|{alpha_set}|{method}"


def book_slug(key: str) -> str:
    """Filesystem-safe form of a book key."""
    return key.replace("|", "__").replace(" ", "_")


@dataclass(frozen=True)
class PaperConfig:
    """Settings for paper trading. Override any field in ``<root>/config.json``.

    Attributes:
        root: Output folder for all runtime files.
        pool_dir: Read-only alpha pool artifacts.
        research_cache_dir: Read-only research matrix cache (membership, dollar volume).
        secret_file: JSON with ``key`` and ``secret`` for the futures testnet.
        universes: Research universes to run shadow books for.
        testnet_universes: Research universes that also get a testnet variant
            (``<name>_testnet``): the same ranking rule restricted to symbols the
            testnet lists. These are the books that can actually be paper traded.
        data_start: First day of live 5m klines. Must leave room for the 20-day
            feature warm-up and the MVO lookback before ``live_start``.
        live_start: First bar of the shadow books. Also anchors the weekly MVO
            rebalance schedule, so it must never change once books exist.
        executed_books: Books traded together through the one testnet account.
            Their targets are netted into one set of orders, and each book's
            share is tracked in ``execution/ledger.json``.
        capital_usdt: Gross notional of each executed book on the testnet.
        shadow_capital_usd: Book size assumed by the shadow cost model.
        no_trade_band_usdt: Skip order differences smaller than this notional.
        max_gross: Reject targets whose gross exposure exceeds this.
        max_symbol_weight: Log a warning when a single absolute weight is larger.
            Not blocking: the published books exceed 0.25 on some bars.
        pending_symbol_hours: A member symbol whose data is behind by less than
            this is treated as a failed download, and its universe is not
            recorded this cycle. Older than this, it is treated as halted.
        max_order_notional_usdt: Orders above this notional are clipped.
        max_leverage: Reject when the total capital of the executed books exceeds
            this multiple of the testnet margin balance.
        max_drawdown_frac: Halt orders when margin balance falls this far below its peak.
        min_symbol_coverage: Fraction of executed-book symbols that must have the
            latest bar for a cycle to proceed.
        candidate_rank: Symbols ranked at or above this by approximate ADV get 5m data.
        mvo_lookback_hours: MVO estimation window (published value: 720).
        mvo_rebalance_hours: MVO rebalance interval (published value: 168).
        mvo_max_weight: MVO per-alpha cap (published value: 0.25).
        request_pause_seconds: Delay between market-data requests.
        request_weight_per_minute: Budget for Binance request weight, shared by all
            download threads. The exchange limit is 2400 per minute per IP.
    """

    root: Path = field(default_factory=lambda: PAPER_TRADING_DIR)
    pool_dir: Path = field(default_factory=lambda: ALPHA_POOL_DIR)
    research_cache_dir: Path = field(default_factory=lambda: MATRIX_CACHE_DIR)
    secret_file: Path = field(default_factory=lambda: SECRET_DIR / "binance_testnet")
    universes: tuple[str, ...] = UNIVERSES
    testnet_universes: tuple[str, ...] = UNIVERSES

    data_start: str = "2026-09-01"
    live_start: str = "2026-11-01"

    executed_books: tuple[str, ...] = (
        "Universe20_testnet|Alpha Pool|Equal Weight",
        "Universe50_testnet|Alpha Pool|Equal Weight",
        "Universe80_testnet|Alpha Pool|Equal Weight",
        "Universe100_testnet|Alpha Pool|Equal Weight",
    )
    capital_usdt: float = 3_750.0
    shadow_capital_usd: float = 1_000_000.0
    no_trade_band_usdt: float = 0.0

    max_gross: float = 1.05
    max_symbol_weight: float = 0.25
    pending_symbol_hours: float = 6.0
    max_order_notional_usdt: float = 2_500.0
    max_leverage: float = 4.0
    max_drawdown_frac: float = 0.25
    min_symbol_coverage: float = 0.9

    candidate_rank: int = 160
    mvo_lookback_hours: int = 720
    mvo_rebalance_hours: int = 168
    mvo_max_weight: float = 0.25
    request_pause_seconds: float = 0.15
    request_weight_per_minute: int = 1200

    # -- derived paths ----------------------------------------------------
    @property
    def klines_dir(self) -> Path:
        return self.root / "data" / "klines"

    @property
    def total_capital_usdt(self) -> float:
        return self.capital_usdt * len(self.executed_books)

    @property
    def executed_universes(self) -> list[str]:
        """Universes of the executed books, in order, without repeats."""
        return list(dict.fromkeys(b.split("|")[0] for b in self.executed_books))

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def state_dir(self) -> Path:
        return self.root / "state"

    @property
    def books_dir(self) -> Path:
        return self.root / "books"

    @property
    def execution_dir(self) -> Path:
        return self.root / "execution"

    @property
    def reports_dir(self) -> Path:
        return self.root / "reports"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def kill_file(self) -> Path:
        return self.state_dir / "KILL"

    def universe_names(self) -> list[str]:
        """Research universes followed by their testnet variants."""
        return list(self.universes) + [testnet_universe(u) for u in self.testnet_universes]

    def book_keys(self) -> list[str]:
        """All book keys (research books, then testnet books), in a stable order."""
        return [book_key(u, s, m) for u in self.universe_names() for s in ALPHA_SETS for m in METHODS]

    def ensure_dirs(self) -> None:
        for d in (self.klines_dir, self.state_dir, self.books_dir, self.execution_dir, self.reports_dir, self.logs_dir):
            d.mkdir(parents=True, exist_ok=True)


def load_config(root: Path | None = None) -> PaperConfig:
    """Build the config, applying overrides from ``<root>/config.json`` when present."""
    cfg = PaperConfig() if root is None else PaperConfig(root=Path(root))
    path = cfg.root / "config.json"
    if not path.exists():
        return cfg
    overrides = json.loads(path.read_text(encoding="utf-8"))
    known = {f.name: f for f in fields(PaperConfig)}
    unknown = sorted(set(overrides) - set(known))
    if unknown:
        raise ValueError(f"unknown keys in {path}: {unknown}")
    cast: dict[str, object] = {}
    for name, value in overrides.items():
        current = getattr(cfg, name)
        if isinstance(current, Path):
            cast[name] = Path(value)
        elif isinstance(current, tuple):
            cast[name] = tuple(value)
        elif isinstance(current, float):
            cast[name] = float(value)
        else:
            cast[name] = value
    cfg = replace(cfg, **cast)
    missing = sorted(set(cfg.testnet_universes) - set(cfg.universes))
    if missing:
        raise ValueError(f"testnet_universes {missing} must also be listed in universes")
    unknown_books = [b for b in cfg.executed_books if b not in cfg.book_keys()]
    if unknown_books or not cfg.executed_books or len(set(cfg.executed_books)) != len(cfg.executed_books):
        raise ValueError(f"executed_books must be distinct configured books; bad: {unknown_books}")
    return cfg
