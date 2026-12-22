"""Step 1 of PattCards Branch A v2: H&S candidate detection and OHLC trade simulation.

Runs the upstream H&S detector (order=6, early_find=False) over every symbol of the
universe on the shared 1h matrix cache, simulates each trade (entry at the open after the
break, stop / target / timeout with the OHLC adverse rule, 6 bps round trip) and writes

    artifacts/pattcards/detector/<universe>_patterns.parquet
    artifacts/pattcards/detector/<universe>_trades.parquet
    artifacts/pattcards/detector/results/all_universes_{comparison_table,reconciliation_audit}.csv

Usage::

    python scripts/pattcards/detect_and_simulate.py                       # Universe20 (final study)
    python scripts/pattcards/detect_and_simulate.py --universes Universe20 Universe50
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pattcards.simulator.trade_simulator import DEFAULT_UNIVERSES, run_all_universes_pipeline  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--universes", nargs="+", default=list(DEFAULT_UNIVERSES),
                        help="Universes to process (default: Universe20)")
    args = parser.parse_args()
    run_all_universes_pipeline(tuple(args.universes))


if __name__ == "__main__":
    main()
