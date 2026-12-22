"""Operator benchmark harness.

Makes the spec's "benchmark before optimising" policy executable. Times every
operator at the project's two real matrix shapes so optimisation effort can be
aimed at measured hot spots instead of guesses.

Usage::

    python scripts/quantcards/bench_operators.py
    python scripts/quantcards/bench_operators.py --shape 5m --repeat 5
"""

from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

# Allow `python scripts/<name>.py` from the repo root without an editable install.
import sys as _sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_REPO_ROOT))

from quantcards.operators.registry import get_operators

#: Real research shapes: 1h x Top100, and native 5m x full symbol set.
SHAPES: dict[str, tuple[int, int]] = {
    "1h": (17_000, 100),
    "5m": (210_000, 450),
    "small": (2_000, 50),
}

WINDOW = 24


def make_matrix(rows: int, cols: int, seed: int = 0) -> pd.DataFrame:
    """Random walk panel with a realistic dynamic-universe NaN pattern."""
    rng = np.random.default_rng(seed)
    index = pd.date_range("2021-01-01", periods=rows, freq="h", tz="UTC")
    columns = [f"SYM{i:03d}" for i in range(cols)]
    values = 100.0 * np.exp(
        (rng.standard_normal((rows, cols)) * 0.01).cumsum(axis=0)
    )
    frame = pd.DataFrame(values, index=index, columns=columns)
    # Blank out ~10% of cells in contiguous blocks, mimicking universe churn.
    for j in range(cols):
        if j % 10 == 0:
            start = (j * 37) % max(rows - 100, 1)
            frame.iloc[start : start + rows // 20, j] = np.nan
    return frame


def time_call(func, *args, repeat: int = 3, **kwargs) -> float:
    """Best-of-``repeat`` wall time in milliseconds."""
    best = float("inf")
    for _ in range(repeat):
        started = time.perf_counter()
        func(*args, **kwargs)
        best = min(best, time.perf_counter() - started)
    return best * 1e3


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shape", choices=sorted(SHAPES), default="1h")
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()

    rows, cols = SHAPES[args.shape]
    x = make_matrix(rows, cols, seed=1)
    y = make_matrix(rows, cols, seed=2)

    print(f"\nshape={args.shape} ({rows} x {cols}), best of {args.repeat}\n")
    print(f"{'operator':<26}{'ms':>10}{'cells/ms':>14}")
    print("-" * 50)

    results: list[tuple[str, float]] = []
    cells = rows * cols

    for spec in get_operators():
        kwargs: dict[str, object] = {}
        if spec.requires_window:
            kwargs["window"] = WINDOW
        if spec.name == "power":
            kwargs["exponent"] = 2.0
        if spec.name == "clip":
            kwargs["lower"], kwargs["upper"] = -1.0, 1.0

        operands = [x] if spec.arity == 1 else [x, y]
        if spec.name == "where":
            operands = [x > 100.0, x, y]

        try:
            elapsed = time_call(
                spec.function, *operands, repeat=args.repeat, **kwargs
            )
        except Exception as exc:  # noqa: BLE001 - benchmark must not abort
            print(f"{spec.name:<26}{'ERROR':>10}  {exc}")
            continue

        results.append((spec.name, elapsed))
        print(f"{spec.name:<26}{elapsed:>10.1f}{cells / elapsed:>14,.0f}")

    print("-" * 50)
    results.sort(key=lambda item: item[1], reverse=True)
    print("\nslowest 8:")
    for name, elapsed in results[:8]:
        print(f"  {name:<24}{elapsed:>9.1f} ms")
    total = sum(elapsed for _, elapsed in results)
    print(f"\ntotal {total:.0f} ms across {len(results)} operators")


if __name__ == "__main__":
    main()
