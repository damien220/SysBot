"""Token-bucket rate limiter for SysBot API."""

import time
import threading
from logger_pkg import get_logger
from config.defaults import RATE_LIMIT_ENABLED, RATE_LIMIT_REQUESTS, RATE_LIMIT_WINDOW

log = get_logger("sysbot.rate_limiter")


class RateLimiter:
    """Per-client sliding-window rate limiter."""

    def __init__(self, max_requests: int = RATE_LIMIT_REQUESTS, window: int = RATE_LIMIT_WINDOW):
        self._max = max_requests
        self._window = window
        self._clients: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, client_id: str) -> bool:
        """Return True if the request is within limits, False if rate-limited."""
        if not RATE_LIMIT_ENABLED:
            return True

        now = time.time()
        cutoff = now - self._window

        with self._lock:
            timestamps = self._clients.get(client_id, [])
            # Prune expired entries
            timestamps = [t for t in timestamps if t > cutoff]

            if len(timestamps) >= self._max:
                log.warning(f"Rate limited: {client_id} ({len(timestamps)}/{self._max} in {self._window}s)")
                self._clients[client_id] = timestamps
                return False

            timestamps.append(now)
            self._clients[client_id] = timestamps
            return True

    def remaining(self, client_id: str) -> int:
        """Return how many requests the client has left in the current window."""
        now = time.time()
        cutoff = now - self._window
        with self._lock:
            timestamps = [t for t in self._clients.get(client_id, []) if t > cutoff]
            return max(0, self._max - len(timestamps))

    def reset(self, client_id: str | None = None) -> None:
        """Reset limits for a client or all clients."""
        with self._lock:
            if client_id:
                self._clients.pop(client_id, None)
            else:
                self._clients.clear()


# Module-level singleton
rate_limiter = RateLimiter()
