"""Health endpoints for Docker, load balancers and orchestrators.

- /api/health/live: the process answers (no dependencies). Use for restarts.
- /api/health/ready: the database and the cache work. Use before sending traffic.

Responses name the failing check but never include error details, hostnames or
credentials.
"""

from __future__ import annotations

import logging

from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger(__name__)


def _database() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")


def _cache() -> None:
    cache.set("health:ready", "1", timeout=5)
    if cache.get("health:ready") != "1":
        raise RuntimeError("cache read-back failed")


CHECKS = {"database": _database, "cache": _cache}


@never_cache
@require_GET
def live(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


@never_cache
@require_GET
def ready(request: HttpRequest) -> JsonResponse:
    results: dict[str, str] = {}
    for name, check in CHECKS.items():
        try:
            check()
            results[name] = "ok"
        except Exception:
            logger.exception("Readiness check failed", extra={"check": name})
            results[name] = "error"
    healthy = all(value == "ok" for value in results.values())
    return JsonResponse(
        {"status": "ok" if healthy else "unavailable", "checks": results},
        status=200 if healthy else 503,
    )
