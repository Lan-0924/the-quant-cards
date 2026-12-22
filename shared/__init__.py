"""Shared research foundation used by QuantCards, PattCards and paper trading.

Sub-packages:

* :mod:`shared.data` – Binance ingestion and universe construction
  (:mod:`shared.data.crypto_universe`), wide-matrix normalisation and caching
  (:class:`shared.data.MatrixStore`), data-contract validation and return definitions.
* :mod:`shared.features` – per-symbol price/volume feature engineering.
* :mod:`shared.evaluation` – the metric library (the only place metric formulas live).
* :mod:`shared.paths` – project-root resolution and standard locations.
"""
