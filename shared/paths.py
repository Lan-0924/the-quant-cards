"""Project-root resolution and the standard locations used by every product.

All paths are derived from the location of this file, so code works from any working
directory and on any machine. Large or machine-specific locations can be moved without
editing source code through environment variables:

========================  ==========================================  =========================
Variable                  Meaning                                     Default
========================  ==========================================  =========================
``QUANT_DATA_DIR``        research dataset root (raw / feature_store  ``<root>/research_data``
                          / cache)
``QUANT_ARTIFACTS_DIR``   artifact root (alpha pools, checkpoints,    ``<root>/artifacts``
                          results)
``PAPER_TRADING_DIR``     paper-trading runtime folder (state, logs,  ``<artifacts>/paper_trading``
                          books, klines)
``QUANT_CONFIG_DIR``      run configurations (CNN training, locked    ``<root>/configs``
                          filter); rewritten by select_threshold
``QUANT_SECRET_DIR``      folder holding API credential files         ``<root>/secret``
========================  ==========================================  =========================
"""

from __future__ import annotations

import os
from pathlib import Path

#: Repository root: the folder that contains ``pyproject.toml``.
PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else default


# --- top-level locations ---------------------------------------------------
DATA_DIR: Path = _env_path("QUANT_DATA_DIR", PROJECT_ROOT / "research_data")
ARTIFACTS_DIR: Path = _env_path("QUANT_ARTIFACTS_DIR", PROJECT_ROOT / "artifacts")
CONFIG_DIR: Path = _env_path("QUANT_CONFIG_DIR", PROJECT_ROOT / "configs")
DOCS_DIR: Path = PROJECT_ROOT / "docs"
SECRET_DIR: Path = _env_path("QUANT_SECRET_DIR", PROJECT_ROOT / "secret")

# --- shared research dataset (layout documented in research_data/README.md) --
RAW_DIR: Path = DATA_DIR / "raw"
FEATURE_STORE_DIR: Path = DATA_DIR / "feature_store" / "price_volume"
MATRIX_CACHE_DIR: Path = DATA_DIR / "cache" / "matrix"
KLINE_CACHE_DIR: Path = DATA_DIR / "cache" / "klines"
DATA_RESULTS_DIR: Path = DATA_DIR / "results"
SAMPLES_DIR: Path = DATA_DIR / "samples"

# --- QuantCards artifacts ----------------------------------------------------
QUANTCARDS_ARTIFACTS: Path = ARTIFACTS_DIR / "quantcards"
ALPHA_POOL_DIR: Path = QUANTCARDS_ARTIFACTS / "alpha_pool"
AUTOALPHA_RUNS_DIR: Path = QUANTCARDS_ARTIFACTS / "autoalpha_runs"
QUALIFICATION_DIR: Path = QUANTCARDS_ARTIFACTS / "qualification"
ALLOCATION_DIR: Path = QUANTCARDS_ARTIFACTS / "allocation"
MVO_3BPS_DIR: Path = ALLOCATION_DIR / "alpha_level_mvo"
MVO_6BPS_DIR: Path = ALLOCATION_DIR / "alpha_level_mvo_6bps"
REALISTIC_COSTS_DIR: Path = QUANTCARDS_ARTIFACTS / "realistic_costs"
METRICS_AUDIT_DIR: Path = QUANTCARDS_ARTIFACTS / "metrics_audit"
QUANTCARDS_REPORTS_DIR: Path = QUANTCARDS_ARTIFACTS / "reports"

# --- PattCards artifacts -----------------------------------------------------
PATTCARDS_ARTIFACTS: Path = ARTIFACTS_DIR / "pattcards"
PATTCARDS_CONFIG_DIR: Path = CONFIG_DIR / "pattcards"
PATTCARDS_DETECTOR_DIR: Path = PATTCARDS_ARTIFACTS / "detector"          # candidates + simulated trades
PATTCARDS_DATASET_DIR: Path = PATTCARDS_ARTIFACTS / "dataset"            # CNN dataset (.npz + metadata)
PATTCARDS_CHECKPOINT_DIR: Path = PATTCARDS_ARTIFACTS / "cnn" / "checkpoints"
PATTCARDS_CNN_LOG_DIR: Path = PATTCARDS_ARTIFACTS / "cnn" / "logs"      # training logs, scans, holdout scores
PATTCARDS_RESULTS_DIR: Path = PATTCARDS_ARTIFACTS / "analysis" / "results"
PATTCARDS_CHARTS_DIR: Path = PATTCARDS_ARTIFACTS / "analysis" / "charts"
PATTCARDS_REPORTS_DIR: Path = PATTCARDS_ARTIFACTS / "reports"            # generated markdown reports
PATTCARDS_PAPER_FIG_DIR: Path = DOCS_DIR / "research" / "papers" / "pattcards_paper" / "figures"

# --- Paper trading -------------------------------------------------------------
PAPER_TRADING_DIR: Path = _env_path("PAPER_TRADING_DIR", ARTIFACTS_DIR / "paper_trading")


def project_path(relative: str | os.PathLike[str]) -> Path:
    """Resolve a path stored in a config file relative to the project root.

    Paths under ``artifacts/`` or ``research_data/`` follow ``QUANT_ARTIFACTS_DIR`` /
    ``QUANT_DATA_DIR`` when those overrides are set, so a reproduction run can be redirected
    to a scratch copy. Absolute paths are returned unchanged.
    """
    p = Path(relative)
    if p.is_absolute():
        return p
    parts = p.parts
    if parts and parts[0] == "artifacts":
        return ARTIFACTS_DIR.joinpath(*parts[1:])
    if parts and parts[0] == "research_data":
        return DATA_DIR.joinpath(*parts[1:])
    return PROJECT_ROOT / p
