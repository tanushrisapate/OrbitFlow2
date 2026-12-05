from collections import defaultdict, deque
import threading
import time

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """In-memory per-IP sliding-window rate limiter for auth endpoints."""

    def __init__(
        self,
        max_requests: int = 10,
        window_seconds: int = 60,
        *,
        trust_proxy_headers: bool = False,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.trust_proxy_headers = trust_proxy_headers
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _resolve_client_ip(self, request: Request) -> str:
        if self.trust_proxy_headers:
            forwarded = request.headers.get("x-forwarded-for", "")
            hops = [ip.strip() for ip in forwarded.split(",") if ip.strip()]
            if hops:
                # Use the rightmost IP added by the trusted edge proxy to resist client-injected prefixes.
                return hops[-1]
        return request.client.host if request.client else "unknown"

    def check(self, request: Request, scope: str) -> None:
        client_ip = self._resolve_client_ip(request)
        key = f"{scope}:{client_ip}"
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many authentication attempts. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)
            # Prune stale keys periodically to bound memory under scan traffic.
            if len(self._hits) > 1024:
                stale_keys = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
                for stale_key in stale_keys:
                    del self._hits[stale_key]
