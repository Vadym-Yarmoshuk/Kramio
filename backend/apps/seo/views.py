"""Storefront pages with metadata, robots.txt and sitemaps: on the platform's storefront
host (/store/<id>/...) and on a store's own domain (plan U3.12, short paths)."""

import logging
from datetime import datetime
from urllib.parse import urlsplit
from xml.sax.saxutils import escape as xml_escape

from django.conf import settings
from django.http import Http404, HttpResponse, HttpResponsePermanentRedirect
from django.views.decorators.http import require_safe

from backend.apps.carts.storefront_api import _active_store
from backend.apps.catalog.models import Product
from backend.apps.domains.services import origin, store_base_url, verified_hostname
from backend.apps.seo.services import (
    StorefrontUnavailable,
    absolute,
    page_meta,
    render,
    storefront_html,
)
from backend.apps.stores.models import Store

logger = logging.getLogger(__name__)


def _moved(request, url: str) -> HttpResponsePermanentRedirect:
    """301 to the same page elsewhere, with the query string (filters, payment results)."""
    query = request.META.get("QUERY_STRING", "")
    return HttpResponsePermanentRedirect(f"{url}?{query}" if query else url)


@require_safe
def storefront_page(request, store_id, rest=""):
    if hostname := verified_hostname(store_id):
        # The store moved to its own domain: one address for buyers and search engines.
        return _moved(request, f"{origin(hostname)}/{rest}")
    return _page(page_meta(store_id, rest))


@require_safe
def domain_page(request, rest=""):
    """Every page of a store's own domain: the store comes from the host."""
    if rest.startswith(("api/", "admin/")):
        raise Http404  # an API path that this domain does not serve is not a page
    store_id = request.domain_store_id
    return _page(page_meta(store_id, rest), domain_store_id=store_id)


@require_safe
def domain_store_path(request, store_id, rest=""):
    """An old /store/<id>/... link on the store's domain: the same page, short path."""
    if str(store_id) != request.domain_store_id:
        raise Http404
    return _moved(request, f"/{rest}")


def _page(meta, *, domain_store_id: str | None = None) -> HttpResponse:
    try:
        html = storefront_html()
    except StorefrontUnavailable:
        logger.exception("The storefront HTML is not available")
        return HttpResponse(
            "The store is temporarily unavailable.", status=503, content_type="text/plain"
        )
    response = HttpResponse(
        render(html, meta, domain_store_id=domain_store_id),
        status=meta.status,
        content_type="text/html; charset=utf-8",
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


@require_safe
def domain_robots_txt(request):
    home = store_base_url(request.domain_store_id)
    body = (
        "User-agent: *\n"
        "Disallow: /checkout\n"
        "Disallow: /order/\n"
        "Disallow: /account\n"
        "Disallow: /api/\n"
        f"Sitemap: {home}sitemap.xml\n"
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
    # A store with its own domain lists its pages in that domain's sitemap: a sitemap
    # index may only point at sitemaps on its own host.
    stores = (
        Store.objects.filter(status=Store.Status.ACTIVE, organization__status="active")
        .exclude(custom_domain__status="verified")
        .order_by("created_at")
    )
    entries = [(absolute(f"/store/{store.id}/sitemap.xml"), store.updated_at) for store in stores]
    return _xml("sitemapindex", entries, "sitemap")


@require_safe
def store_sitemap(request, store_id):
    if hostname := verified_hostname(store_id):
        return _moved(request, f"{origin(hostname)}/sitemap.xml")
    return _sitemap(store_id)


@require_safe
def domain_sitemap(request):
    return _sitemap(request.domain_store_id)


def _sitemap(store_id) -> HttpResponse:
    store = _active_store(store_id)
    if store is None:
        return HttpResponse("Store not found.", status=404, content_type="text/plain")
    products = Product.objects.filter(store=store, status=Product.Status.ACTIVE).order_by("name")
    home = store_base_url(store.id)
    entries: list[tuple[str, datetime | None]] = [(home, store.updated_at)]
    entries += [(f"{home}product/{p.slug}", p.updated_at) for p in products]
    return _xml("urlset", entries, "url")
