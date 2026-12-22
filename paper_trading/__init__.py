"""Paper trading layer: live data, signals, shadow books and testnet execution.

Nothing in this package writes to ``artifacts/quantcards/`` or ``research_data/``; the published
pool, weights and matrix cache are read-only inputs. All runtime output goes under
``artifacts/paper_trading/`` (``shared.paths.PAPER_TRADING_DIR``, override with ``--root`` or the
``PAPER_TRADING_DIR`` environment variable).
"""
