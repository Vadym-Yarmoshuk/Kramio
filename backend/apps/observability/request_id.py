"""A request ID for every HTTP request, in the response header and in every log line.

Nginx sends its own `$request_id` in X-Request-ID, so proxy and application logs share
one ID. A client-supplied value is accepted only when it looks like an ID; otherwise a
new one is generated, so log lines cannot be forged through this header.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Callable
from contextvars import ContextVar

from django.http import HttpRequest, HttpResponse

HEADER = "X-Request-ID"
_META_KEY = "HTTP_X_REQUEST_ID"
_VALID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

_current: ContextVar[str | None] = ContextVar("request_id", default=None)


def current_request_id() -> str | None:
    return _current.get()


def _incoming_or_new(request: HttpRequest) -> str:
    candidate = request.META.get(_META_KEY, "")
    return candidate if _VALID.match(candidate) else uuid.uuid4().hex


class RequestIDMiddleware:
    """Put first in MIDDLEWARE so every later log line carries the ID."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request_id = _incoming_or_new(request)
        request.request_id = request_id  # type: ignore[attr-defined]
        token = _current.set(request_id)
        try:
            response = self.get_response(request)
        finally:
            _current.reset(token)
        response[HEADER] = request_id
        return response


class RequestIDLogFilter(logging.Filter):
    """Adds `request_id`, and the `trace_id` and `span_id` of the current span (plan U2.5),
    to every log record (None outside a request or a trace)."""

    def filter(self, record: logging.LogRecord) -> bool:
        from backend.apps.observability.tracing import log_ids

        record.request_id = current_request_id()
        record.trace_id, record.span_id = log_ids()
        return True
