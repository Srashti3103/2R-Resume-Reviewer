"""Bounded, process-local fixed-window rate limiting primitives."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import heapq
import hmac
import math
import secrets
import threading
import time
from collections.abc import Callable


@dataclass(frozen=True)
class RateLimitDecision:
    """Outcome of consuming one request from a fixed-window bucket."""

    allowed: bool
    retry_after_seconds: int


class RateLimiter:
    """Thread-safe process-local limiter storing keyed digests, not identifiers.

    State is bounded by ``max_entries`` and expires using a monotonic clock.
    Each instance has an ephemeral keyed-hash secret, so IPs, account names,
    and user IDs are not retained in the bucket table or its expiry queue.
    """

    def __init__(
        self,
        *,
        max_entries: int = 50_000,
        clock: Callable[[], float] = time.monotonic,
        key_secret: bytes | None = None,
    ) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be positive")
        self._max_entries = max_entries
        self._clock = clock
        self._key_secret = key_secret or secrets.token_bytes(32)
        self._lock = threading.Lock()
        self._windows: dict[bytes, tuple[float, int]] = {}
        self._expirations: list[tuple[float, bytes]] = []

    def _opaque_key(self, scope: str, identifier: str) -> bytes:
        message = f"{scope}\0{identifier}".encode("utf-8", errors="strict")
        return hmac.new(self._key_secret, message, hashlib.sha256).digest()

    def _expire(self, now: float) -> None:
        while self._expirations and self._expirations[0][0] <= now:
            expires_at, key = heapq.heappop(self._expirations)
            current = self._windows.get(key)
            if current is not None and current[0] == expires_at:
                del self._windows[key]

    def consume(
        self,
        *,
        scope: str,
        identifier: str,
        limit: int,
        window_seconds: int,
    ) -> RateLimitDecision:
        """Record one attempt and report whether its bucket remains available."""
        if not scope or not identifier or limit < 1 or window_seconds < 1:
            raise ValueError("A valid rate-limit scope, identifier, and window are required")

        now = self._clock()
        key = self._opaque_key(scope, identifier)
        with self._lock:
            self._expire(now)
            current = self._windows.get(key)
            if current is not None:
                expires_at, count = current
                if count >= limit:
                    return RateLimitDecision(
                        allowed=False,
                        retry_after_seconds=max(1, math.ceil(expires_at - now)),
                    )
                self._windows[key] = (expires_at, count + 1)
                return RateLimitDecision(allowed=True, retry_after_seconds=0)

            if len(self._windows) >= self._max_entries:
                # Fail closed for new identifiers rather than evicting live
                # buckets and allowing a caller to reset its own quota.
                retry_after = (
                    max(1, math.ceil(self._expirations[0][0] - now))
                    if self._expirations
                    else window_seconds
                )
                return RateLimitDecision(allowed=False, retry_after_seconds=retry_after)

            expires_at = now + window_seconds
            self._windows[key] = (expires_at, 1)
            heapq.heappush(self._expirations, (expires_at, key))
            return RateLimitDecision(allowed=True, retry_after_seconds=0)
