"""Panel endpoints for the store's own domain (plan U3.12), and Caddy's internal "ask"."""

from __future__ import annotations

from django.core.cache import cache
from django.http import HttpResponse
from django.views.decorators.http import require_safe
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.domains import dns
from backend.apps.domains.models import StoreDomain
from backend.apps.domains.services import (
    TXT_PREFIX,
    DomainError,
    check,
    origin,
    remove_domain,
    set_domain,
    store_for_host,
    target_host,
)
from backend.apps.openapi import errors
from backend.apps.security.ratelimit import rate_limit
from backend.apps.stores.api import STORE_PERMISSIONS, tenant_store_or_none

TARGET_ADDRESSES_KEY = "domains:target-addresses"
TARGET_ADDRESSES_SECONDS = 600


class StoreDomainSerializer(serializers.ModelSerializer):
    txt_name = serializers.SerializerMethodField(help_text="Name of the TXT record to add.")
    txt_value = serializers.CharField(source="token", read_only=True)
    url = serializers.SerializerMethodField(help_text="The storefront address when active.")

    class Meta:
        model = StoreDomain
        fields = (
            "hostname",
            "status",
            "problem",
            "txt_name",
            "txt_value",
            "url",
            "verified_at",
            "last_checked_at",
            "created_at",
        )
        read_only_fields = fields

    def get_txt_name(self, domain) -> str:
        return f"{TXT_PREFIX}.{domain.hostname}"

    def get_url(self, domain) -> str | None:
        if domain.status != StoreDomain.Status.VERIFIED:
            return None
        return f"{origin(domain.hostname)}/"


class DomainStateSerializer(serializers.Serializer):
    domain = StoreDomainSerializer(allow_null=True)
    target = serializers.CharField(help_text="The CNAME target: the platform's storefront host.")
    addresses = serializers.ListField(
        child=serializers.CharField(),
        help_text="Addresses of the target, for A/AAAA records of a bare domain (may be empty).",
    )


class DomainRequestSerializer(serializers.Serializer):
    hostname = serializers.CharField(max_length=253)


def _target_addresses() -> list[str]:
    """Best effort, cached: DNS may not know the target (development)."""
    cached = cache.get(TARGET_ADDRESSES_KEY)
    if cached is None:
        try:
            cached = sorted(dns.addresses(target_host()))
        except dns.LookupFailed:
            cached = []
        cache.set(TARGET_ADDRESSES_KEY, cached, TARGET_ADDRESSES_SECONDS)
    return cached


def _state(store) -> dict:
    domain = StoreDomain.objects.filter(store=store).first()
    return {
        "domain": StoreDomainSerializer(domain).data if domain else None,
        "target": target_host(),
        "addresses": _target_addresses(),
    }


@extend_schema(
    methods=["GET"],
    responses={200: DomainStateSerializer, **errors(403, 404)},
    summary="The store's own domain and the DNS records it needs",
)
@extend_schema(
    methods=["PUT"],
    request=DomainRequestSerializer,
    responses={200: DomainStateSerializer, **errors(400, 403, 404)},
    summary="Set the store's own domain (a new name starts the DNS checks again)",
)
@extend_schema(
    methods=["DELETE"],
    request=None,
    responses={200: DomainStateSerializer, **errors(403, 404)},
    summary="Remove the store's own domain (the platform address works again)",
)
@api_view(["GET", "PUT", "DELETE"])
@permission_classes(STORE_PERMISSIONS)
def store_domain(request, store_id):
    store = tenant_store_or_none(request, store_id)
    if store is None:
        return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "PUT":
        serializer = DomainRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            set_domain(store, serializer.validated_data["hostname"])
        except DomainError as exc:
            return Response({"hostname": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
    elif request.method == "DELETE":
        remove_domain(store)
    return Response(_state(store))


@extend_schema(
    request=None,
    responses={200: DomainStateSerializer, **errors(403, 404, 429)},
    summary="Check the DNS records of the store's domain now",
)
@api_view(["POST"])
@permission_classes(STORE_PERMISSIONS)
@rate_limit("sensitive")
def store_domain_check(request, store_id):
    store = tenant_store_or_none(request, store_id)
    domain = StoreDomain.objects.filter(store=store).first() if store else None
    if domain is None:
        return Response({"detail": "Domain not found."}, status=status.HTTP_404_NOT_FOUND)
    check(domain, manual=True)
    return Response(_state(store))


@require_safe
def ask(request):
    """Caddy's on-demand TLS asks here before it requests a certificate for a name:
    200 only for an active store domain. Internal: the proxies answer 404 for it."""
    hostname = request.GET.get("domain", "").strip().lower().rstrip(".")
    if hostname and len(hostname) <= 253 and store_for_host(hostname):
        return HttpResponse("ok", content_type="text/plain")
    return HttpResponse("unknown domain", status=404, content_type="text/plain")
