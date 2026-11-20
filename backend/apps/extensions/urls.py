"""Mount the API URLs that installed extensions declare."""

from __future__ import annotations

from django.urls import URLPattern, URLResolver, include, path

from backend.apps.extensions.base import extension_configs


def extension_urlpatterns() -> list[URLPattern | URLResolver]:
    """URL patterns of every installed extension that declares `api_urls`."""
    patterns: list[URLPattern | URLResolver] = []
    used: dict[str, str] = {}
    for config in extension_configs():
        if not config.api_urls:
            continue
        prefix = config.get_api_prefix()
        if prefix in used:
            raise ValueError(f"Extensions {used[prefix]} and {config.name} share {prefix!r}.")
        used[prefix] = config.name
        patterns.append(path(f"api/v1/{prefix}/", include(config.api_urls)))
    return patterns
