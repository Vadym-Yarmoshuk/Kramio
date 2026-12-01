"""Automatic activity entries for changes made in the panel (plan U2.12).

`ActivityMiddleware` marks a request as a panel change: an unsafe method on /api/v1/
outside the storefront. Model signals then record every create, update and delete of
organization data (models with an `organization` field) made while that request runs,
with the signed-in user (or API key) as the actor and the changed fields.

- The entry is saved in the same transaction as the change: a rolled-back change (a CSV
  check, an error) leaves nothing.
- Only signed-in users count: provider webhooks, storefront buyers and background jobs
  are not panel changes.
- Secrets, tokens, hashes and passwords are masked; long values are shortened.
- QuerySet.update() and bulk operations send no signals and are not recorded.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime
from decimal import Decimal
from functools import cache
from typing import Any
from uuid import UUID

from django.apps import apps
from django.db import models
from django.db.models.signals import post_delete, post_init, post_save
from django.http import HttpRequest, HttpResponse

from backend.apps.observability.request_id import current_request_id

MASK = "***"
SENSITIVE = ("secret", "token", "password", "hash")
IGNORED_FIELDS = {"id", "organization_id", "created_at", "updated_at", "last_used_at"}
# Bookkeeping and logs of their own: recorded elsewhere or not a user's change.
EXCLUDED_MODELS = {
    "activity.activityentry",
    "events.outboxevent",
    "integrations.webhookdelivery",
    "exchange.transfer",
    "catalog.stockmovement",
    "carts.cart",
    "notifications.notification",  # reading a notification is not an organization change
}
EXCLUDED_PREFIXES = ("/api/v1/storefront/",)
MAX_TEXT = 200
MAX_JSON = 500

_request: ContextVar[HttpRequest | None] = ContextVar("activity_request", default=None)
_INITIAL = "_activity_initial"


class ActivityMiddleware:
    """Marks panel write requests; put after AuthenticationMiddleware."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        tracked = (
            request.method not in ("GET", "HEAD", "OPTIONS")
            and request.path.startswith("/api/v1/")
            and not request.path.startswith(EXCLUDED_PREFIXES)
        )
        token = _request.set(request if tracked else None)
        try:
            return self.get_response(request)
        finally:
            _request.reset(token)


def _actor(request: HttpRequest):
    """(user, label, type) or None when nobody is signed in."""
    from backend.apps.activity.models import ActivityEntry

    # DRF copies the authenticated user (session or API key) to the Django request.
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return None
    if getattr(user, "is_service_account", False):
        from backend.apps.integrations.models import ApiKey

        key = ApiKey.objects.filter(membership__user=user).only("name").first()
        label = f"API key: {key.name}" if key else user.email
        return user, label[:255], ActivityEntry.ActorType.API_KEY
    return user, user.email, ActivityEntry.ActorType.USER


@cache
def _tracked_models() -> frozenset[type[models.Model]]:
    return frozenset(
        model
        for model in apps.get_models()
        if any(field.name == "organization" for field in model._meta.concrete_fields)
        and model._meta.label_lower not in EXCLUDED_MODELS
    )


def _fields(model: type[models.Model]) -> list[str]:
    return [
        field.attname
        for field in model._meta.concrete_fields
        if field.attname not in IGNORED_FIELDS
    ]


def _plain(name: str, value: Any) -> Any:
    if any(word in name for word in SENSITIVE):
        return MASK if value not in (None, "") else value
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, Decimal | UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, dict | list):
        text = json.dumps(value, default=str)
        return value if len(text) <= MAX_JSON else f"{text[:MAX_JSON]}…"
    text = str(value)
    return text if len(text) <= MAX_TEXT else f"{text[:MAX_TEXT]}…"


def _values(instance: models.Model) -> dict[str, Any]:
    data = instance.__dict__
    return {name: data[name] for name in _fields(type(instance)) if name in data}


def _active() -> HttpRequest | None:
    return _request.get()


@contextmanager
def paused() -> Iterator[None]:
    """No automatic entries inside: for changes that must not copy personal data into
    the log (GDPR erasure writes one entry of its own)."""
    token = _request.set(None)
    try:
        yield
    finally:
        _request.reset(token)


def record(
    request, *, organization_id, action, object_type, object_id, object_repr, changes=None
) -> None:
    """An explicit entry (for example "personal data erased") by the request's actor."""
    from backend.apps.activity.models import ActivityEntry

    actor = _actor(request) if request is not None else None
    user, label, actor_type = actor or (None, "Kramio (scheduled)", ActivityEntry.ActorType.USER)
    ActivityEntry.objects.create(
        organization_id=organization_id,
        actor=user,
        actor_label=label,
        actor_type=actor_type,
        action=action,
        object_type=object_type,
        object_id=str(object_id),
        object_repr=object_repr[:MAX_TEXT],
        changes=changes or {},
        request_id=current_request_id() or "",
        method=getattr(request, "method", "") or "",
        path=(getattr(request, "path", "") or "")[:300],
    )


def _remember(sender, instance, **kwargs) -> None:
    if _active() is not None and sender in _tracked_models():
        setattr(instance, _INITIAL, _values(instance))


def _write(instance: models.Model, action: str, changes: dict) -> None:
    from backend.apps.activity.models import ActivityEntry

    request = _active()
    if request is None:
        return
    actor = _actor(request)
    organization_id = getattr(instance, "organization_id", None)
    if actor is None or organization_id is None:
        return
    user, label, actor_type = actor
    ActivityEntry.objects.create(
        organization_id=organization_id,
        actor=user,
        actor_label=label,
        actor_type=actor_type,
        action=action,
        object_type=instance._meta.label_lower,
        object_id=str(instance.pk),
        object_repr=str(instance)[:MAX_TEXT],
        changes=changes,
        request_id=current_request_id() or "",
        method=request.method or "",
        path=request.path[:300],
    )


def _saved(sender, instance, created, raw=False, **kwargs) -> None:
    if raw or _active() is None or sender not in _tracked_models():
        return
    now = _values(instance)
    if created:
        changes = {
            name: [None, _plain(name, value)]
            for name, value in now.items()
            if value not in (None, "", [], {})
        }
        _write(instance, "created", changes)
    else:
        before = getattr(instance, _INITIAL, None)
        if before is None:
            return
        changes = {
            name: [_plain(name, before[name]), _plain(name, value)]
            for name, value in now.items()
            if name in before and before[name] != value
        }
        if changes:
            _write(instance, "updated", changes)
    setattr(instance, _INITIAL, now)


def _deleted(sender, instance, **kwargs) -> None:
    if _active() is None or sender not in _tracked_models():
        return
    _write(instance, "deleted", {})


def connect() -> None:
    post_init.connect(_remember, dispatch_uid="activity.remember")
    post_save.connect(_saved, dispatch_uid="activity.saved")
    post_delete.connect(_deleted, dispatch_uid="activity.deleted")
