# Universe methodology

The studio uses QuantCard's dynamic universes unchanged:

- **Membership files:** `research_data/cache/matrix/membership__Universe{20,50,80,100}_2021-2026.parquet`.
- **Built by:** `shared/data/crypto_universe/` (`config.py`, `universe.py`).
- **The studio never rebuilds them.** If a membership file is missing, the read-only provider
  refuses to build it, and simulations on that universe fail with `data_unavailable`.

| | Rule |
| --- | --- |
| Market | Binance USDT-M perpetual futures |
| Ranking | Each month (UTC), symbols are ranked by 30-day average daily dollar (quote) volume, using only data **before** the month starts (point in time) |
| Eligibility | Listing age ≥ 180 days |
| Survivorship | Inactive, settled and delisted symbols are included |
| Hysteresis | A symbol enters at rank ≤ entry rank; a member stays until its rank > exit rank |
| Application | Membership is fixed for the whole month and masks every hourly bar of that month |

| Universe | Entry rank | Exit rank | Members per month* | Distinct assets* |
| --- | --- | --- | --- | --- |
| U20 | 20 | 25 | 20–25 | 150 |
| U50 | 50 | 60 | 50–59 | 277 |
| U80 | 80 | 95 | 59–95 | 355 |
| U100 | 100 | 120 | 59–119 | 392 |

\* Measured from the membership files, July 2021 → September 2026 (63 months).

Because of hysteresis, a universe can hold more names than its nominal size. Early months of U80
and U100 hold fewer, because not enough symbols met the age rule yet.

The ranks and the ADV and age parameters shown in the app come from
`backend/studio/registry/universe_docs.json`. A test (`tests/test_datasets.py`) parses
`shared/data/crypto_universe/config.py` (with `ast`, nothing executed) and fails if they differ.
The member counts in the dataset explorer are computed live from the membership files.

## Consequences for results

- An asset contributes only in months when it is a member. A rolling window that spans a month in
  which the asset was out of the universe sees NaN for that month.
- `n_symbols` on a result counts the assets that were members at any point in the chosen period,
  not the number held at one time.
