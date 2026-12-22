"""End-to-end pipeline: symbols -> download -> ADV30 -> universes -> export."""

from __future__ import annotations

import logging

from .binance_client import BinanceClient
from .config import Config
from .downloader import Downloader
from .export import export_universe
from .universe import (
    build_monthly_universes,
    compute_adv,
    compute_daily_dollar_volume,
    compute_delisting_dates,
    compute_listing_dates,
)

logger = logging.getLogger(__name__)


def run_pipeline(config: Config) -> None:
    """Execute the full universe construction pipeline."""
    client = BinanceClient(config)

    # Step 1: candidate symbols -------------------------------------------
    symbols = client.get_usdt_symbols()

    # Step 2: historical 5m OHLCV -----------------------------------------
    downloader = Downloader(config, client)
    ohlcv = downloader.download_all(symbols)
    logger.info("Downloaded data for %d symbols", len(ohlcv))

    # Step 3: ADV30 ---------------------------------------------------------
    daily_dv = compute_daily_dollar_volume(ohlcv)
    adv30 = compute_adv(daily_dv, config.adv_window_days)

    # Step 4: dynamic universes with hysteresis ------------------------------
    listing_dates = compute_listing_dates(ohlcv)
    delisting_dates = compute_delisting_dates(ohlcv)
    universes = build_monthly_universes(
        adv30,
        listing_dates,
        config,
        delisting_dates=delisting_dates,
        daily_dollar_volume=daily_dv,
    )

    # Step 5: export ----------------------------------------------------------
    for name, membership in universes.items():
        export_universe(name, membership, ohlcv, config)

    logger.info("Pipeline complete. Files written to %s", config.raw_dir)
