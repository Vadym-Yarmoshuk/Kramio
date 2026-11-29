"""Error reporting to a Sentry-compatible service (Sentry, GlitchTip, ...), off by default.

Set SENTRY_DSN to switch it on. Unhandled errors in requests and Celery tasks, and log
records at ERROR level, are sent with the request ID, the environment and the release.

Personal data stays out: no cookies, no request bodies, no user details, no IP address,
and only a short list of harmless headers. Query string values are removed, because some
URLs carry secrets (a carrier's webhook key, sign-in codes). Order tokens and other
secrets in headers never leave the server.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, cast

from backend.apps.observability.request_id import current_request_id

if TYPE_CHECKING:
    from sentry_sdk.types import Event, Hint

# Request headers worth seeing in an error report; everything else is dropped.
SAFE_HEADERS = frozenset(
    {"accept", "accept-language", "content-type", "content-length", "host", "user-agent"}
)
REMOVED = "[removed]"


def _strip_query(query: Any) -> Any:
    """Keep the parameter names (useful for diagnosis), drop the values."""
    if isinstance(query, str):
        names = [part.split("=", 1)[0] for part in query.split("&") if part]
        return "&".join(f"{name}={REMOVED}" for name in names)
    if isinstance(query, dict):
        return dict.fromkeys(query, REMOVED)
    return REMOVED if query else query


def scrub(event: Event, hint: Hint | None = None) -> Event:
    """`before_send`: remove personal data and secrets from an event; add the request ID."""
    data = cast(dict[str, Any], event)
    request = data.get("request")
    if isinstance(request, dict):
        request.pop("cookies", None)
        request.pop("data", None)
        request.pop("env", None)
        if request.get("query_string"):
            request["query_string"] = _strip_query(request["query_string"])
        if isinstance(request.get("url"), str):
            request["url"] = request["url"].split("?", 1)[0]
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {
                name: value for name, value in headers.items() if name.lower() in SAFE_HEADERS
            }
    data.pop("user", None)
    request_id = current_request_id()
    if request_id:
        data.setdefault("tags", {})["request_id"] = request_id
    return event


def init_error_reporting(*, debug: bool, version: str) -> bool:
    """Start the SDK when SENTRY_DSN is set. Returns whether reporting is on."""
    dsn = os.getenv("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn,
        environment=os.getenv("SENTRY_ENVIRONMENT", "development" if debug else "production"),
        release=os.getenv("SENTRY_RELEASE") or f"kramio@{version}",
        # Performance tracing costs quota; off unless asked for (0.0 to 1.0).
        traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0")),
        # What the SDK collects by itself; `scrub` below checks every event again.
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_headers": {"request": {"mode": "allowlist", "terms": sorted(SAFE_HEADERS)}},
            "http_bodies": [],
            "url_query_params": {"mode": "off"},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
        max_request_body_size="never",
        before_send=scrub,
    )
    return True
