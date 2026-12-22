"""Compact storage of result series (no pickle: numpy ``.npz`` with ``allow_pickle=False``)."""

from __future__ import annotations

import io
import json

import numpy as np
import pandas as pd

FORMAT_VERSION = 1


def encode(equity: pd.Series, notes: list[str] | None = None) -> bytes:
    idx = pd.DatetimeIndex(equity.index)
    if idx.tz is not None:
        idx = idx.tz_convert("UTC")
    t = idx.as_unit("s").asi8.astype("int64")  # epoch seconds (UTC)
    v = equity.to_numpy(dtype="float64")
    meta = json.dumps({"v": FORMAT_VERSION, "notes": notes or []}).encode()
    buf = io.BytesIO()
    np.savez_compressed(buf, t=t, equity=v.astype("float32"), meta=np.frombuffer(meta, dtype=np.uint8))
    return buf.getvalue()


def decode(blob: bytes) -> tuple[np.ndarray, np.ndarray, dict]:
    with np.load(io.BytesIO(blob), allow_pickle=False) as z:
        t = z["t"].astype("int64")
        v = z["equity"].astype("float64")
        meta = json.loads(bytes(z["meta"].tobytes()).decode()) if "meta" in z.files else {}
    return t, v, meta


def downsample_daily(t: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Last equity value of each UTC day, stamped at the day's last bar."""
    if len(t) == 0:
        return t, v
    day = t // 86400
    last = np.r_[day[1:] != day[:-1], True]
    return t[last], v[last]


def drawdown(v: np.ndarray) -> np.ndarray:
    """Drawdown from the running peak, in units of initial capital (same as QuantCard MaxDD)."""
    if len(v) == 0:
        return v
    return np.maximum.accumulate(v) - v
