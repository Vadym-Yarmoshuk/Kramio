"""Fixed-window rate limits stored in the Django cache (Valkey in Docker Compose).

Use on views that strangers can call and that cost something: cart changes, checkout,
payment simulation, invitation acceptance.

    @rate_limit("checkout")
    @require_POST
    def checkout(request, store_id): ...

Rates come from settings.RATE_LIMITS ("10/min", "120/m", "1000/hour", "5/s").
By default only unsafe methods (POST, PUT, PATCH, DELETE) count.
"""

from __future__ import annotations

import functools
import time
from collections.abc import Callable, Iterable
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, JsonResponse

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_PERIODS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_rate(rate: str) -> tuple[int, int]:
    """'10/min' → (10, 60)."""
    count, _, period = rate.partition("/")
    seconds = _PERIODS.get(period.strip()[:1].lower())
    if not count.strip().isdigit() or seconds is None:
        raise ValueError(f"Invalid rate {rate!r}; use e.g. '10/min'.")
    return int(count), seconds


def client_ip(request: HttpRequest) -> str:
    """Client address behind `TRUSTED_PROXY_COUNT` reverse proxies (Nginx = 1).

    With 1 trusted proxy, the last X-Forwarded-For entry is the address Nginx saw. A
    client cannot spoof it by sending its own X-Forwarded-For, because Nginx appends.
    Set TRUSTED_PROXY_COUNT=0 when Django is reachable without a proxy.
    """
    proxies = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if proxies and forwarded:
        addresses = [address.strip() for address in forwarded.split(",") if address.strip()]
        if addresses:
            return addresses[-min(proxies, len(addresses))]
    return request.META.get("REMOTE_ADDR", "") or "unknown"


def _hit(scope: str, ident: str, limit: int, period: int) -> tuple[bool, int]:
    """Count one request; returns (allowed, seconds until the window resets)."""
    now = int(time.time())
    window = now - now % period
    key = f"ratelimit:{scope}:{ident}:{window}"
    cache.add(key, 0, timeout=period + 1)
    try:
        count = cache.incr(key)
    except ValueError:  # the key expired between add() and incr()
        cache.set(key, 1, timeout=period + 1)
        count = 1
    return count <= limit, window + period - now


def rate_limit(scope: str, methods: Iterable[str] = UNSAFE_METHODS) -> Callable:
    """Limit requests per client IP for `scope` (a key of settings.RATE_LIMITS)."""
    counted = frozenset(methods)

    def decorator(view: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(view)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
            if request.method in counted:
                limit, period = parse_rate(settings.RATE_LIMITS[scope])
                allowed, retry_after = _hit(scope, client_ip(request), limit, period)
                if not allowed:
                    response = JsonResponse(
                        {"detail": "Too many requests. Try again later.", "code": "rate_limited"},
                        status=429,
                    )
                    response["Retry-After"] = str(max(retry_after, 1))
                    return response
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
