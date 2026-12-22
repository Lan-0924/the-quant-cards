"""Paper trading for QuantCard: shadow books on live data plus Binance Futures testnet orders.

Signals use Binance **mainnet public** market data. Orders go only to the
Binance USDS-M Futures **testnet** (credentials in ``secret/binance_testnet``).
All output is written under ``artifacts/paper_trading/`` (or ``--root``).

Usage::

    python scripts/paper_trading/paper_trade.py bootstrap            # once: universe + kline history (about 10 minutes)
    python scripts/paper_trading/paper_trade.py parity               # signal parity against published weights (slow)
    python scripts/paper_trading/paper_trade.py parity --data        # live vs research feature matrices on the overlap
    python scripts/paper_trading/paper_trade.py run-once             # one cycle, orders planned but NOT sent
    python scripts/paper_trading/paper_trade.py run-once --live      # one cycle, orders sent to the testnet
    python scripts/paper_trading/paper_trade.py loop --live          # run every hour at minute 01
    python scripts/paper_trading/paper_trade.py report               # write artifacts/paper_trading/reports/report.md
    python scripts/paper_trading/paper_trade.py dashboard            # write artifacts/paper_trading/dashboard/ (index.html + data.json)
    python scripts/paper_trading/paper_trade.py flatten --live       # close all testnet positions

To stop order submission, create the file ``artifacts/paper_trading/state/KILL``.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from paper_trading import cycle  # noqa: E402
from paper_trading.config import load_config  # noqa: E402

logger = logging.getLogger("paper_trade")


def _loop(cfg, live: bool, minute: int) -> None:
    import pandas as pd

    while True:
        now = pd.Timestamp.now(tz="UTC")
        target = now.floor("h") + pd.Timedelta(minutes=minute)
        if target <= now:
            target += pd.Timedelta(hours=1)
        wait = (target - now).total_seconds()
        logger.info("next cycle at %s UTC (local clock), sleeping %.0fs", target.strftime("%H:%M"), wait)
        time.sleep(wait)
        try:
            logger.info("cycle result: %s", cycle.run_cycle(cfg, live=live))
        except Exception:
            logger.exception("cycle failed; will retry next hour")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=None, help="Output folder (default: paper_trading/)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("bootstrap", help="Build live universe membership and download kline history")
    p = sub.add_parser("parity", help="Check that the live code reproduces research")
    p.add_argument("--data", action="store_true", help="Compare live feature matrices with the research cache")
    p.add_argument("--universe", action="append", help="Limit signal parity to these universes")
    p = sub.add_parser("run-once", help="Run one hourly cycle")
    p.add_argument("--live", action="store_true", help="Send orders to the testnet (default: plan only)")
    p = sub.add_parser("loop", help="Run a cycle every hour")
    p.add_argument("--live", action="store_true", help="Send orders to the testnet (default: plan only)")
    p.add_argument("--minute", type=int, default=1, help="Minute past the hour to start (default: 1)")
    sub.add_parser("report", help="Write the markdown report")
    sub.add_parser("dashboard", help="Write the monitoring page to artifacts/paper_trading/dashboard/")
    p = sub.add_parser("flatten", help="Close all testnet positions")
    p.add_argument("--live", action="store_true", help="Send the closing orders (default: list only)")
    args = parser.parse_args()

    cfg = load_config(args.root)
    cycle.setup_logging(cfg)

    if args.command == "bootstrap":
        cycle.bootstrap(cfg)
    elif args.command == "parity":
        if args.data:
            table = cycle.data_parity(cfg)
            print(table.to_string(index=False))
        else:
            table = cycle.signal_parity(cfg, tuple(args.universe) if args.universe else None)
            print(table.to_string(index=False))
            if not table["match"].all():
                logger.error("signal parity FAILED")
                return 1
            logger.info("signal parity passed for %d books", len(table))
    elif args.command == "run-once":
        logger.info("cycle result: %s", cycle.run_cycle(cfg, live=args.live))
    elif args.command == "loop":
        _loop(cfg, args.live, args.minute)
    elif args.command == "report":
        logger.info("report written to %s", cycle.write_report(cfg))
    elif args.command == "dashboard":
        from paper_trading.dashboard import write_dashboard

        logger.info("dashboard written to %s", write_dashboard(cfg))
    elif args.command == "flatten":
        logger.info("%d closing orders %s", cycle.flatten(cfg, live=args.live), "sent" if args.live else "listed (not sent)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
