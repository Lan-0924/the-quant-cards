"""Small persistence helpers: atomic writes, JSON state, run lock, append-only tables."""

from __future__ import annotations

import csv
import json
import os
import time
from pathlib import Path
from typing import Any, Iterable

import pandas as pd


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def atomic_write_parquet(frame: pd.DataFrame, path: Path, *, index: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    frame.to_parquet(tmp, engine="pyarrow", index=index)
    os.replace(tmp, path)


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    atomic_write_bytes(path, json.dumps(value, indent=2, default=str).encode("utf-8"))


def append_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    """Append dict rows to a CSV, writing the header on first use.

    The header is fixed by the first batch; later rows must use the same keys.
    """
    rows = list(rows)
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists()
    if new_file:
        header = list(rows[0].keys())
    else:
        with path.open("r", newline="", encoding="utf-8") as fh:
            header = next(csv.reader(fh))
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


class RunLock:
    """Exclusive lock file so two cycles never overlap.

    A lock older than ``stale_seconds`` is treated as left behind by a crashed
    run and is taken over.
    """

    def __init__(self, path: Path, stale_seconds: float = 45 * 60) -> None:
        self.path = path
        self.stale_seconds = stale_seconds
        self._held = False

    def __enter__(self) -> "RunLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and time.time() - self.path.stat().st_mtime > self.stale_seconds:
            self.path.unlink(missing_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise RuntimeError(f"another paper trading run holds {self.path}") from None
        with os.fdopen(fd, "w") as fh:
            fh.write(str(os.getpid()))
        self._held = True
        return self

    def __exit__(self, *exc: object) -> None:
        if self._held:
            self.path.unlink(missing_ok=True)
            self._held = False


def append_frozen_rows(path: Path, new: pd.DataFrame) -> pd.DataFrame:
    """Append rows of ``new`` whose index is later than everything already stored.

    Rows already on disk are never rewritten, so the file records what the
    system targeted at the time, even if a later recomputation would differ.
    Returns the full stored frame.
    """
    if path.exists():
        old = pd.read_parquet(path, engine="pyarrow")
        fresh = new.loc[new.index > old.index[-1]] if len(old) else new
        if fresh.empty:
            return old
        combined = pd.concat([old, fresh.reindex(columns=old.columns.union(fresh.columns, sort=False))])
    else:
        if new.empty:
            return new
        combined = new
    atomic_write_parquet(combined, path)
    return combined
