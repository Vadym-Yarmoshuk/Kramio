"""GDPR tools in the panel (plan U2.13). Guide: docs/guides/privacy.md."""

from __future__ import annotations

import json

from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from backend.apps.activity import capture
from backend.apps.activity.models import ActivityEntry
from backend.apps.openapi import errors
from backend.apps.orders.models import Customer
from backend.apps.privacy import services
from backend.apps.privacy.models import PrivacySettings
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import ALL_METHODS, TenantMember, allows

# Personal data of all customers: owners and admins only (never API keys, which cannot
# have these roles).
PRIVACY_PERMISSIONS: list[type[BasePermission]] = [
    TenantMember,
    allows(Capability.MANAGE_MEMBERS, methods=ALL_METHODS),
]
NOT_FOUND = {"detail": "Customer not found."}


class AnonymizeRequestSerializer(serializers.Serializer):
    confirm_email = serializers.EmailField(
        help_text="The customer's current email, typed again to confirm."
    )


class AnonymizeResultSerializer(serializers.Serializer):
    orders = serializers.IntegerField()
    addresses = serializers.IntegerField()
    saved_checkout_addresses = serializers.IntegerField()
    download_records = serializers.IntegerField()
    webhook_deliveries = serializers.IntegerField()
    activity_entries = serializers.IntegerField()


class PrivacySettingsSerializer(serializers.Serializer):
    anonymize_customers_after_months = serializers.IntegerField(
        min_value=6,
        max_value=240,
        allow_null=True,
        help_text="Erase customers inactive for this many months; null: never.",
    )
    activity_retention_days = serializers.IntegerField(read_only=True)
    webhook_delivery_retention_days = serializers.IntegerField(read_only=True)
    download_details_retention_days = serializers.IntegerField(read_only=True)


def _customer(request, customer_id) -> Customer | None:
    return Customer.objects.for_tenant(current_tenant(request)).filter(id=customer_id).first()


@extend_schema(
    responses={
        200: OpenApiResponse(response=OpenApiTypes.OBJECT, description="application/json file"),
        **errors(403, 404),
    },
    summary="Download everything the organization keeps about a customer (GDPR)",
)
@api_view(["GET"])
@permission_classes(PRIVACY_PERMISSIONS)
def export_customer(request, customer_id):
    customer = _customer(request, customer_id)
    if customer is None:
        return Response(NOT_FOUND, status=404)
    data = services.export_customer(customer)
    capture.record(
        request,
        organization_id=customer.organization_id,
        action=ActivityEntry.Action.EXPORTED,
        object_type="orders.customer",
        object_id=customer.id,
        object_repr=str(customer.id),
    )
    response = HttpResponse(
        json.dumps(data, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2),
        content_type="application/json; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="customer-{customer.id}.json"'
    response["Cache-Control"] = "no-store"
    return response


@extend_schema(
    request=AnonymizeRequestSerializer,
    responses={200: AnonymizeResultSerializer, **errors(400, 403, 404, 409)},
    summary="Erase a customer's personal data (orders and invoices stay)",
)
@api_view(["POST"])
@permission_classes(PRIVACY_PERMISSIONS)
def anonymize_customer(request, customer_id):
    customer = _customer(request, customer_id)
    if customer is None:
        return Response(NOT_FOUND, status=404)
    serializer = AnonymizeRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    if serializer.validated_data["confirm_email"].lower() != customer.email.lower():
        return Response({"confirm_email": "Type the customer's email to confirm."}, status=400)
    try:
        result = services.anonymize_customer(customer, request=request)
    except services.PrivacyError as exc:
        return Response({"detail": str(exc)}, status=409)
    return Response(result)


@extend_schema(
    methods=["GET"],
    responses={200: PrivacySettingsSerializer, **errors(403)},
    summary="Data retention settings",
)
@extend_schema(
    methods=["PATCH"],
    request=PrivacySettingsSerializer,
    responses={200: PrivacySettingsSerializer, **errors(400, 403)},
    summary="Change data retention settings",
)
@api_view(["GET", "PATCH"])
@permission_classes(PRIVACY_PERMISSIONS)
def privacy_settings(request):
    from django.conf import settings

    tenant = current_tenant(request)
    row, _ = PrivacySettings.objects.get_or_create(organization_id=tenant.organization_id)
    if request.method == "PATCH":
        serializer = PrivacySettingsSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if "anonymize_customers_after_months" in serializer.validated_data:
            row.anonymize_customers_after_months = serializer.validated_data[
                "anonymize_customers_after_months"
            ]
            row.save()
    return Response(
        {
            "anonymize_customers_after_months": row.anonymize_customers_after_months,
            "activity_retention_days": settings.ACTIVITY_RETENTION_DAYS,
            "webhook_delivery_retention_days": settings.WEBHOOK_DELIVERY_RETENTION_DAYS,
            "download_details_retention_days": settings.DOWNLOAD_DETAILS_RETENTION_DAYS,
        }
    )
