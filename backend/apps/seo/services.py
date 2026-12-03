"""Server-side metadata for storefront pages.

Search engines and link previews (Facebook, Slack, messengers) read the HTML without
running the single-page app. Django serves the built storefront.html for /store/ pages
(and for every page of a store's own domain, plan U3.12) with a title, description,
canonical URL, Open Graph tags and JSON-LD for the page; the app then starts as usual.
Values come from the same queries as the storefront API, so they never show a product or
price the storefront would hide.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils.html import escape

from backend.apps.carts.storefront_api import (
    _active_store,
    _product_data,
    _stock_for,
    _storefront_products,
)

# The storefront API's own queries: only active stores, products, variants and prices.
from backend.apps.domains.services import site_origin, store_base_url
from backend.apps.reviews.services import summaries as review_summaries
from backend.apps.stores.serializers import store_logo_url

logger = logging.getLogger(__name__)

DESCRIPTION_LENGTH = 160
TEMPLATE_CACHE_KEY = "seo:storefront-html"
IN_STOCK = "https://schema.org/InStock"
OUT_OF_STOCK = "https://schema.org/OutOfStock"


class StorefrontUnavailable(Exception):
    """The built storefront.html could not be loaded."""


@dataclass
class PageMeta:
    title: str
    canonical: str
    description: str = ""
    image: str | None = None
    og_type: str = "website"
    site_name: str = ""
    lang: str = "en"
    noindex: bool = False
    status: int = 200
    json_ld: dict | None = None
    price: tuple[str, str] | None = None  # (lowest amount, currency) for Open Graph


def absolute(path: str) -> str:
    return f"{settings.STOREFRONT_BASE_URL}{path}"


def shorten(text: str, limit: int = DESCRIPTION_LENGTH) -> str:
    """One line of plain text, cut at a word boundary."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def storefront_html() -> str:
    """The built storefront.html: from a URL (dev server, internal static site) or a file."""
    seconds = settings.STOREFRONT_HTML_CACHE_SECONDS
    if seconds and (cached := cache.get(TEMPLATE_CACHE_KEY)):
        return cached
    source = settings.STOREFRONT_HTML_URL
    try:
        if source.startswith(("http://", "https://")):
            response = requests.get(source, timeout=5)
            response.raise_for_status()
            html = response.text
        else:
            html = Path(source).read_text(encoding="utf-8")
    except (requests.RequestException, OSError) as exc:
        raise StorefrontUnavailable(f"{type(exc).__name__} for {source}") from exc
    if "</head>" not in html:
        raise StorefrontUnavailable(f"No </head> in {source}")
    if seconds:
        cache.set(TEMPLATE_CACHE_KEY, html, seconds)
    return html


def _offers(data: dict, url: str) -> dict | None:
    variants = data["variants"]
    if not variants:
        return None
    currency = data["currency"]
    if len(variants) == 1:
        variant = variants[0]
        return {
            "@type": "Offer",
            "price": variant["price"],
            "priceCurrency": currency,
            "availability": IN_STOCK if variant["available"] else OUT_OF_STOCK,
            "url": url,
        }
    prices = [Decimal(variant["price"]) for variant in variants]
    return {
        "@type": "AggregateOffer",
        "lowPrice": str(min(prices)),
        "highPrice": str(max(prices)),
        "priceCurrency": currency,
        "offerCount": len(variants),
        "availability": IN_STOCK if data["available"] else OUT_OF_STOCK,
    }


def page_meta(store_id, rest: str = "") -> PageMeta:
    """Metadata for a storefront path: /store/<store_id>/<rest>."""
    store = _active_store(store_id)
    if store is None:
        return PageMeta(title="Not found", canonical=absolute("/"), noindex=True, status=404)
    home = store_base_url(store.id)
    site = site_origin(store.id)
    common = {"site_name": store.name, "lang": (store.default_locale or "en")[:2]}
    parts = [part for part in rest.split("/") if part]

    if not parts:
        logo = store_logo_url(store)
        return PageMeta(
            title=store.name,
            description=shorten(store.tagline) or store.name,
            canonical=home,
            image=f"{site}{logo}" if logo else None,
            json_ld={
                "@context": "https://schema.org",
                "@type": "WebSite",
                "name": store.name,
                "url": home,
            },
            **common,
        )

    if parts[0] == "product" and len(parts) == 2:
        product = _storefront_products(store).filter(slug=parts[1]).first()
        if product is None:
            return PageMeta(
                title=f"Not found – {store.name}",
                canonical=home,
                noindex=True,
                status=404,
                **common,
            )
        data = _product_data(product, store, _stock_for(store, [product]), attributes={})
        url = f"{home}product/{product.slug}"
        # The 1280 px rendition suits link previews; without it the original is served.
        images = [f"{site}{image['url']}?w=1280" for image in data["images"]]
        description = shorten(product.description) or product.name
        json_ld: dict = {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": product.name,
            "description": description,
            "url": url,
        }
        if images:
            json_ld["image"] = images
        if len(data["variants"]) == 1:
            json_ld["sku"] = data["variants"][0]["sku"]
        if offers := _offers(data, url):
            json_ld["offers"] = offers
        rating = review_summaries([product.id])[str(product.id)]
        if rating["count"]:
            json_ld["aggregateRating"] = {
                "@type": "AggregateRating",
                "ratingValue": rating["average"],
                "reviewCount": rating["count"],
                "bestRating": 5,
                "worstRating": 1,
            }
        prices = [Decimal(variant["price"]) for variant in data["variants"]]
        return PageMeta(
            title=f"{product.name} – {store.name}",
            description=description,
            canonical=url,
            image=images[0] if images else None,
            og_type="product",
            json_ld=json_ld,
            price=(str(min(prices)), data["currency"]) if prices else None,
            **common,
        )

    # Checkout, the buyer's order page and other app pages: not for search engines.
    return PageMeta(title=store.name, canonical=home, noindex=True, **common)


def _json_ld(data: dict) -> str:
    """JSON for a <script> block: <, > and & are escaped, so merchant text cannot end it."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _meta(attribute: str, key: str, content: str) -> str:
    return f'<meta {attribute}="{escape(key)}" content="{escape(content)}">'


def render(html: str, meta: PageMeta, *, domain_store_id: str | None = None) -> str:
    """The storefront HTML with the page's metadata in <head>. On a store's own domain
    the app reads the store from the `kramio-store` tag (its paths have no store ID)."""
    tags = [f"<title>{escape(meta.title)}</title>"]
    if domain_store_id:
        tags.append(_meta("name", "kramio-store", domain_store_id))
    if meta.description:
        tags.append(_meta("name", "description", meta.description))
    tags.append(f'<link rel="canonical" href="{escape(meta.canonical)}">')
    if meta.noindex:
        tags.append(_meta("name", "robots", "noindex, nofollow"))
    open_graph = {
        "og:title": meta.title,
        "og:description": meta.description,
        "og:url": meta.canonical,
        "og:type": meta.og_type,
        "og:site_name": meta.site_name,
        "og:image": meta.image or "",
    }
    tags += [_meta("property", key, value) for key, value in open_graph.items() if value]
    if meta.price:
        tags.append(_meta("property", "product:price:amount", meta.price[0]))
        tags.append(_meta("property", "product:price:currency", meta.price[1]))
    tags.append(_meta("name", "twitter:card", "summary_large_image" if meta.image else "summary"))
    if meta.json_ld:
        tags.append(f'<script type="application/ld+json">{_json_ld(meta.json_ld)}</script>')

    html = re.sub(r"<title>.*?</title>\s*", "", html, count=1, flags=re.S)
    html = re.sub(
        r'<html lang="[^"]*"', lambda _match: f'<html lang="{escape(meta.lang)}"', html, count=1
    )
    return html.replace("</head>", "\n".join(tags) + "\n</head>", 1)
