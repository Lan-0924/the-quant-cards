"""In-process token-bucket rate limiter.

Deliberately simple and suitable for the single-instance MVP only. Limitations (documented
in docs/operations/RATE_LIMITING.md): counters are per process and in memory, are lost on
restart, are not shared between processes or hosts (the API must run with one uvicorn
worker), and do not stop distributed attacks.
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass


@dataclass(slots=True)
class _Bucket:
    tokens: float
    updated: float


class TokenBucketLimiter:
    """Buckets keyed by ``(scope, key)``; capacity ``per_minute``, refilled continuously."""

    def __init__(self, max_keys: int = 100_000, clock=time.monotonic) -> None:  # noqa: ANN001
        self._buckets: OrderedDict[tuple[str, str], _Bucket] = OrderedDict()
        self._lock = threading.Lock()
        self._max_keys = max_keys
        self._clock = clock

    def hit(self, scope: str, key: str, per_minute: int, cost: float = 1.0) -> float:
        """Consume ``cost`` tokens. Returns 0 if allowed, else seconds until allowed."""
        if per_minute <= 0:
            return 0.0
        capacity = float(per_minute)
        rate = per_minute / 60.0
        now = self._clock()
        with self._lock:
            bucket = self._buckets.get((scope, key))
            if bucket is None:
                bucket = _Bucket(tokens=capacity, updated=now)
                self._buckets[(scope, key)] = bucket
                if len(self._buckets) > self._max_keys:
                    self._buckets.popitem(last=False)
            else:
                self._buckets.move_to_end((scope, key))
                bucket.tokens = min(capacity, bucket.tokens + (now - bucket.updated) * rate)
                bucket.updated = now
            if bucket.tokens >= cost:
                bucket.tokens -= cost
                return 0.0
            return max(1.0, math.ceil((cost - bucket.tokens) / rate))

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


limiter = TokenBucketLimiter()
