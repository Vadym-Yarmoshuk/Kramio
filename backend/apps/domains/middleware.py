"""Host check for the platform's own names and the stores' domains (plan U3.12).

Django's ALLOWED_HOSTS is a fixed list, but store domains are added in the panel. So
ALLOWED_HOSTS is "*" and this middleware, first in the chain, does the same check: a
platform name (PLATFORM_HOSTS) is served as before; an active store domain is served with
its own URLconf (storefront pages and the storefront API only); any other host gets 400,
exactly like Django's DisallowedHost.
"""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import DisallowedHost
from django.http.request import split_domain_port, validate_host

from backend.apps.domains.services import store_for_host

STORE_DOMAIN_URLCONF = "config.urls_store_domain"


class HostMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # The raw host (X-Forwarded-Host or Host, as Django reads it), not yet validated.
        raw_host = request._get_raw_host()
        hostname, _port = split_domain_port(raw_host)
        request.store_domain = None
        request.domain_store_id = None
        if hostname and validate_host(hostname, settings.PLATFORM_HOSTS):
            return self.get_response(request)
        store_id = store_for_host(hostname) if hostname else None
        if store_id is None:
            raise DisallowedHost(f"Invalid HTTP_HOST header: {raw_host!r}.")
        request.store_domain = hostname
        request.domain_store_id = store_id
        request.urlconf = STORE_DOMAIN_URLCONF
        return self.get_response(request)
