"""Organization API keys (plan U2.10). Guide: docs/guides/api-keys.md."""

from __future__ import annotations

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from backend.apps.integrations.keys import (
    KEY_ROLE_CHOICES,
    KEY_STATUS_CHOICES,
    create_key,
    revoke_key,
)
from backend.apps.integrations.models import ApiKey
from backend.apps.openapi import errors
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import ALL_METHODS, TenantMember, allows

KEY_PERMISSIONS: list[type[BasePermission]] = [
    TenantMember,
    allows(Capability.MANAGE_MEMBERS, methods=ALL_METHODS),
]


class ApiKeySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    prefix = serializers.CharField(help_text="The visible start of the key: kramio_<prefix>_…")
    role = serializers.ChoiceField(choices=KEY_ROLE_CHOICES)
    status = serializers.ChoiceField(choices=KEY_STATUS_CHOICES)
    created_by = serializers.EmailField(allow_null=True)
    created_at = serializers.DateTimeField()
    expires_at = serializers.DateTimeField(allow_null=True)
    last_used_at = serializers.DateTimeField(allow_null=True)
    revoked_at = serializers.DateTimeField(allow_null=True)


class ApiKeyCreatedSerializer(ApiKeySerializer):
    token = serializers.CharField(help_text="The full key. It is shown only in this response.")


class ApiKeyCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    role = serializers.ChoiceField(choices=KEY_ROLE_CHOICES)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Give the key a name.")
        return value

    def validate_expires_at(self, value):
        if value is not None and value <= timezone.now():
            raise serializers.ValidationError("Choose a date in the future.")
        return value


def _data(key: ApiKey) -> dict:
    return {
        "id": str(key.id),
        "name": key.name,
        "prefix": key.prefix,
        "role": key.role,
        "status": key.status,
        "created_by": key.created_by.email if key.created_by else None,
        "created_at": key.created_at,
        "expires_at": key.expires_at,
        "last_used_at": key.last_used_at,
        "revoked_at": key.revoked_at,
    }


@extend_schema(
    methods=["GET"],
    responses={200: ApiKeySerializer(many=True), **errors(403)},
    summary="List the organization's API keys",
)
@extend_schema(
    methods=["POST"],
    request=ApiKeyCreateSerializer,
    responses={201: ApiKeyCreatedSerializer, **errors(400, 403)},
    summary="Create an API key (the key is returned once)",
)
@api_view(["GET", "POST"])
@permission_classes(KEY_PERMISSIONS)
def api_keys(request):
    tenant = current_tenant(request)
    if request.method == "GET":
        keys = (
            ApiKey.objects.for_tenant(tenant)
            .select_related("membership", "created_by")
            .order_by("-created_at")
        )
        return Response([_data(key) for key in keys])
    serializer = ApiKeyCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    key, token = create_key(
        tenant.organization,
        name=data["name"],
        role=data["role"],
        expires_at=data.get("expires_at"),
        created_by=request.user,
    )
    return Response({**_data(key), "token": token}, status=201)


@extend_schema(
    responses={204: None, **errors(403, 404)},
    summary="Revoke an API key (it stops working at once)",
)
@api_view(["DELETE"])
@permission_classes(KEY_PERMISSIONS)
def api_key_detail(request, key_id):
    key = ApiKey.objects.for_tenant(current_tenant(request)).filter(id=key_id).first()
    if key is None:
        return Response({"detail": "API key not found."}, status=404)
    revoke_key(key)
    return Response(status=204)
