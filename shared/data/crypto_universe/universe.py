"""ADV30 computation and dynamic universe construction with hysteresis."""

from __future__ import annotations

import logging

import pandas as pd

from .config import Config, UniverseSpec

logger = logging.getLogger(__name__)


def compute_daily_dollar_volume(ohlcv: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Aggregate 5m bars into daily dollar volume per symbol.

    Dollar volume per bar is ``close * volume``; daily values are the sum
    of bar-level dollar volume within each UTC day.

    Returns:
        DataFrame indexed by UTC date with one column per symbol.
    """
    series: dict[str, pd.Series] = {}
    for symbol, df in ohlcv.items():
        dv = (df["close"] * df["volume"]).rename("dollar_volume")
        daily = dv.groupby(df["timestamp"].dt.floor("D")).sum()
        series[symbol] = daily
    out = pd.DataFrame(series).sort_index()
    logger.info("Daily dollar volume matrix: %s days x %s symbols", *out.shape)
    return out


def compute_adv(daily_dollar_volume: pd.DataFrame, window_days: int) -> pd.DataFrame:
    """Rolling N-day average dollar volume (ADV) per symbol.

    Requires at least half a window of observations before producing a value.
    """
    return daily_dollar_volume.rolling(
        window=window_days, min_periods=max(1, window_days // 2)
    ).mean()


def compute_listing_dates(ohlcv: dict[str, pd.DataFrame]) -> pd.Series:
    """First observed bar date per symbol (proxy for listing date).

    Note: symbols listed before ``start_date`` all appear to "list" on the
    first day of the sample, which is conservative only for the first
    ~180 days of the sample; symbols genuinely older automatically pass.
    """
    return pd.Series(
        {s: df["timestamp"].min().floor("D") for s, df in ohlcv.items()},
        name="listing_date",
    )


def compute_delisting_dates(ohlcv: dict[str, pd.DataFrame]) -> pd.Series:
    """Last observed bar date per symbol (proxy for delisting/cessation date).

    Used to prevent delisted/inactive assets from entering or persisting in
    the dynamic universe after they have ceased trading (HIGH-05).
    """
    return pd.Series(
        {s: df["timestamp"].max().floor("D") for s, df in ohlcv.items()},
        name="delisting_date",
    )


def _select_with_hysteresis(
    ranks: pd.Series,
    previous: set[str],
    spec: UniverseSpec,
) -> set[str]:
    """Apply entry/exit rank buffer to compute this month's membership.

    New symbols must rank <= ``entry_rank``; incumbents survive while their
    rank stays <= ``exit_rank``.
    """
    entrants = set(ranks[ranks <= spec.entry_rank].index)
    survivors = {s for s in previous if s in ranks.index and ranks[s] <= spec.exit_rank}
    return entrants | survivors


def build_monthly_universes(
    adv: pd.DataFrame,
    listing_dates: pd.Series,
    config: Config,
    delisting_dates: pd.Series | None = None,
    daily_dollar_volume: pd.DataFrame | None = None,
) -> dict[str, pd.DataFrame]:
    """Build month-by-month membership tables for every universe spec.

    At the start of each month, symbols are ranked by the latest available
    ADV value strictly *before* the rebalance date (no look-ahead), the
    listing-age filter is applied, and hysteresis determines membership.
    Membership is fixed for the whole month.

    Returns:
        Mapping of universe name to a DataFrame with columns
        ``month_start`` (Timestamp, UTC) and ``symbol``.
    """
    month_starts = pd.date_range(
        start=config.start_date, end=config.end_date, freq="MS", tz="UTC"
    )
    state: dict[str, set[str]] = {spec.name: set() for spec in config.universes}
    records: dict[str, list[dict]] = {spec.name: [] for spec in config.universes}

    for month_start in month_starts:
        history = adv.loc[adv.index < month_start]
        if history.empty:
            continue
        snapshot = history.iloc[-1].dropna()

        # Listing age filter (>= 180 days at the rebalance date).
        age_days = (month_start - listing_dates).dt.days
        eligible = age_days[age_days >= config.min_listing_age_days].index
        snapshot = snapshot[snapshot.index.isin(eligible)]

        # Delisting / active trading filter (HIGH-05):
        # Exclude assets that ceased trading before this month began.
        if delisting_dates is not None:
            active = delisting_dates[delisting_dates >= month_start].index
            snapshot = snapshot[snapshot.index.isin(active)]
        elif daily_dollar_volume is not None:
            recent_dv = daily_dollar_volume.loc[daily_dollar_volume.index < month_start].tail(3)
            active = recent_dv.dropna(how="all", axis=1).columns
            snapshot = snapshot[snapshot.index.isin(active)]

        if snapshot.empty:
            continue

        ranks = snapshot.rank(ascending=False, method="first")

        for spec in config.universes:
            members = _select_with_hysteresis(ranks, state[spec.name], spec)
            state[spec.name] = members
            records[spec.name].extend(
                {"month_start": month_start, "symbol": s} for s in sorted(members)
            )

    result = {
        name: pd.DataFrame(rows, columns=["month_start", "symbol"])
        for name, rows in records.items()
    }
    for name, df in result.items():
        n_months = df["month_start"].nunique() if not df.empty else 0
        logger.info("%s: %d membership rows over %d months", name, len(df), n_months)
    return result
