"""PattCards — Head & Shoulders detection with a 1-D CNN confirmation filter (Branch A v2).

Pipeline (see docs/modules/pattcards_branch_a_v2.md)::

    shared 1h matrix cache
      -> detector   (upstream H&S detector + adapter)
      -> simulator  (OHLC trade simulator, 6 bps)
      -> dataset    (64-bar normalised OHLCV windows, IS-train / IS-val / holdout)
      -> cnn        (BranchA_CNN, trainer, inference, locked threshold tau*)
      -> evaluation (trade, portfolio and ML metrics)
"""
