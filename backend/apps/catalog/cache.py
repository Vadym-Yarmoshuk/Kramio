"""Cache of the public catalog API in Valkey, with ETags (plan U2.8).

Every organization has a catalog version in the cache. A saved or deleted catalog row
(product, variant, price, image, category, attribute, stock, warehouse or store) raises
the version at once and again when its transaction commits. The store and its
organization are looked up on every request, outside the cache, so a store or an
organization that is no longer active disappears at once.
Cache keys contain the version, so the next request after a change builds a new answer;
old entries expire after `CATALOG_CACHE_SECONDS`. The signals cover every source of
changes: the panel, CSV imports, API keys, orders (stock) and the Django admin. Writes
that skip signals (`QuerySet.update()`, `bulk_create()`) show after the TTL at the latest.

Answers carry an ETag (hash of the body) and `Cache-Control: no-cache`: browsers keep
them and ask again with `If-None-Match`; an unchanged answer is `304` without a body.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models, transaction
from django.db.models.signals import post_delete, post_save
from django.http import HttpRequest, HttpResponse, HttpResponseNotModified

CACHE_CONTROL = "public, no-cache"
VERSION_KEY = "catalog:version:{}"


def _version_key(organization_id) -> str:
    return VERSION_KEY.format(organization_id)


def version(organization_id) -> int:
    """The organization's catalog version. A new or lost key starts from the clock, so a
    lost version never repeats an older one."""
    key = _version_key(organization_id)
    current = cache.get(key)
    if current is None:
        cache.add(key, time.time_ns(), timeout=None)
        current = cache.get(key) or time.time_ns()
    return int(current)


def bump(organization_id) -> None:
    key = _version_key(organization_id)
    try:
        cache.incr(key)
    except ValueError:  # no key yet (or evicted): any new value is newer than the old ones
        cache.set(key, time.time_ns(), timeout=None)


def _organization_of(instance) -> Any:
    if hasattr(instance, "organization_id"):
        return instance.organization_id
    if attribute_id := getattr(instance, "attribute_id", None):  # AttributeValue
        from backend.apps.catalog.models import Attribute

        # Gone in a cascade: the attribute's own delete signal covers it then.
        return (
            Attribute.objects.filter(pk=attribute_id)
            .values_list("organization_id", flat=True)
            .first()
        )
    return None


def _changed(sender, instance, **kwargs) -> None:
    if kwargs.get("raw"):
        return  # fixtures
    organization_id = _organization_of(instance)
    if organization_id is not None:
        invalidate(organization_id)


def invalidate(organization_id) -> None:
    """Make the organization's cached catalog stale. Call it after a write that skips
    model signals (`QuerySet.update()`, `bulk_create()`)."""
    # Now, and again after the commit: between the two, another request may still read
    # the old rows and cache them; the second bump makes that answer stale.
    bump(organization_id)
    transaction.on_commit(lambda: bump(organization_id))


def watched_models() -> list[type[models.Model]]:
    from backend.apps.catalog.inventory_models import StockItem, Warehouse
    from backend.apps.catalog.models import (
        Attribute,
        AttributeValue,
        Category,
        Price,
        Product,
        ProductCategory,
        ProductImage,
        ProductVariant,
    )
    from backend.apps.stores.models import Store

    return [
        Product,
        ProductVariant,
        Price,
        Category,
        ProductCategory,
        ProductImage,
        Attribute,
        AttributeValue,
        Warehouse,
        StockItem,
        Store,
    ]


def connect() -> None:
    for model in watched_models():
        uid = f"catalog-cache-{model._meta.label_lower}"
        post_save.connect(_changed, sender=model, dispatch_uid=f"{uid}-save")
        post_delete.connect(_changed, sender=model, dispatch_uid=f"{uid}-delete")


def _matches(request: HttpRequest, etag: str) -> bool:
    header = request.headers.get("If-None-Match", "")
    tags = {tag.strip().removeprefix("W/") for tag in header.split(",")}
    return "*" in tags or etag in tags


def cached_json(
    request: HttpRequest,
    *,
    organization_id,
    scope: str,
    build: Callable[[], tuple[int, Any]],
) -> HttpResponse:
    """The JSON answer of `build()` (status, data), from the cache when it is there.

    `scope` names the endpoint and its path parameters; the query string is added here.
    Only `200` answers are cached.
    """
    query = json.dumps(sorted(request.GET.lists()), ensure_ascii=False)
    digest = hashlib.sha256(f"{scope}|{query}".encode()).hexdigest()
    key = f"catalog:answer:{organization_id}:{version(organization_id)}:{digest}"
    entry = cache.get(key)
    hit = entry is not None
    if entry is None:
        status, data = build()
        body = json.dumps(data, cls=DjangoJSONEncoder).encode()
        if status != 200:
            return HttpResponse(body, status=status, content_type="application/json")
        entry = (body, f'"{hashlib.sha256(body).hexdigest()[:32]}"')
        cache.set(key, entry, timeout=settings.CATALOG_CACHE_SECONDS)
    body, etag = entry
    response: HttpResponse
    if _matches(request, etag):
        response = HttpResponseNotModified()
    else:
        response = HttpResponse(body, content_type="application/json")
    response["ETag"] = etag
    response["Cache-Control"] = CACHE_CONTROL
    response["X-Catalog-Cache"] = "hit" if hit else "miss"
    return response
