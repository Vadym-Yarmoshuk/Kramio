"""Storefront pages with metadata, robots.txt and sitemaps (served on the storefront host)."""

import logging
from datetime import datetime
from urllib.parse import urlsplit
from xml.sax.saxutils import escape as xml_escape

from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.http import require_safe

from backend.apps.carts.storefront_api import _active_store
from backend.apps.catalog.models import Product
from backend.apps.seo.services import (
    StorefrontUnavailable,
    absolute,
    page_meta,
    render,
    storefront_html,
)
from backend.apps.stores.models import Store

logger = logging.getLogger(__name__)


@require_safe
def storefront_page(request, store_id, rest=""):
    meta = page_meta(store_id, rest)
    try:
        html = storefront_html()
    except StorefrontUnavailable:
        logger.exception("The storefront HTML is not available")
        return HttpResponse(
            "The store is temporarily unavailable.", status=503, content_type="text/plain"
        )
    response = HttpResponse(
        render(html, meta), status=meta.status, content_type="text/html; charset=utf-8"
    )
    # Prices and stock change; the page itself is small, the app assets are cached.
    response["Cache-Control"] = "no-cache"
    return response


@require_safe
def robots_txt(request):
    storefront_host = urlsplit(settings.STOREFRONT_BASE_URL).hostname
    if request.get_host().split(":")[0] != storefront_host:
        body = "User-agent: *\nDisallow: /\n"  # the merchant panel is not for search engines
    else:
        body = (
            "User-agent: *\n"
            "Allow: /store/\n"
            "Disallow: /store/*/checkout\n"
            "Disallow: /store/*/order/\n"
            "Disallow: /\n"
            f"Sitemap: {absolute('/sitemap.xml')}\n"
        )
    return HttpResponse(body, content_type="text/plain; charset=utf-8")


def _xml(root: str, entries: list[tuple[str, datetime | None]], item: str) -> HttpResponse:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<{root} xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for location, modified in entries:
        lastmod = f"<lastmod>{modified.date().isoformat()}</lastmod>" if modified else ""
        lines.append(f"<{item}><loc>{xml_escape(location)}</loc>{lastmod}</{item}>")
    lines.append(f"</{root}>")
    return HttpResponse("\n".join(lines), content_type="application/xml; charset=utf-8")


@require_safe
def sitemap_index(request):
    stores = Store.objects.filter(
        status=Store.Status.ACTIVE, organization__status="active"
    ).order_by("created_at")
    entries = [(absolute(f"/store/{store.id}/sitemap.xml"), store.updated_at) for store in stores]
    return _xml("sitemapindex", entries, "sitemap")


@require_safe
def store_sitemap(request, store_id):
    store = _active_store(store_id)
    if store is None:
        return HttpResponse("Store not found.", status=404, content_type="text/plain")
    products = Product.objects.filter(store=store, status=Product.Status.ACTIVE).order_by("name")
    entries: list[tuple[str, datetime | None]] = [
        (absolute(f"/store/{store.id}/"), store.updated_at)
    ]
    entries += [(absolute(f"/store/{store.id}/product/{p.slug}"), p.updated_at) for p in products]
    return _xml("urlset", entries, "url")
