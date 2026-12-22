"""Shared data layer.

* :mod:`shared.data.crypto_universe` – Binance download, cleaning and dynamic universes.
* :mod:`shared.data.matrix` – :class:`MatrixStore`: long→wide matrices, 1h resampling,
  universe masking and the parquet matrix cache.
* :mod:`shared.data.validation` – the matrix data contract (:func:`validate_matrix`).
* :mod:`shared.data.returns` – PnL bar returns (:func:`bar_returns_from_close`).
"""

from .matrix import (
    AGG_METHODS,
    MatrixStore,
    MatrixStoreConfig,
    forward_returns,
)
from .returns import bar_returns_from_close
from .validation import validate_matrix

__all__ = [
    "AGG_METHODS",
    "MatrixStore",
    "MatrixStoreConfig",
    "forward_returns",
    "bar_returns_from_close",
    "validate_matrix",
]
