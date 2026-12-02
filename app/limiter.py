from collections import defaultdict, deque
from time import monotonic


class RateLimiter:
    """Simple process-local sliding-window limiter, keyed by API key."""

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> tuple[bool, int]:
        now = monotonic()
        events = self._events[key]
        cutoff = now - self.window_seconds
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= self.limit:
            return False, max(1, int(self.window_seconds - (now - events[0])))
        events.append(now)
        return True, 0
