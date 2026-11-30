"""Outgoing webhooks in the panel (plan U2.11). Guide: docs/guides/webhooks.md."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.integrations import webhooks
from backend.apps.integrations.api import KEY_PERMISSIONS
from backend.apps.integrations.models import WebhookDelivery, WebhookEndpoint
from backend.apps.openapi import errors
from backend.apps.tenancy.context import current_tenant

EVENT_CHOICES = tuple((name, name) for name in webhooks.EVENT_TYPES)
NOT_FOUND = {"detail": "Webhook endpoint not found."}


class WebhookEventSerializer(serializers.Serializer):
    type = serializers.CharField()
    description = serializers.CharField()


class WebhookEndpointSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    url = serializers.URLField()
    description = serializers.CharField(allow_blank=True)
    events = serializers.ListField(child=serializers.ChoiceField(choices=EVENT_CHOICES))
    is_active = serializers.BooleanField()
    failing_since = serializers.DateTimeField(allow_null=True)
    disabled_at = serializers.DateTimeField(allow_null=True)
    last_success_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()


class WebhookEndpointWithSecretSerializer(WebhookEndpointSerializer):
    secret = serializers.CharField(help_text="Signs the requests. Shown only in this response.")


class WebhookEndpointWriteSerializer(serializers.Serializer):
    # Checked by webhooks.resolve() (scheme, host, public address), which also accepts
    # Docker service names in local development; URLField would refuse them.
    url = serializers.CharField(max_length=500)
    description = serializers.CharField(max_length=200, required=False, allow_blank=True)
    events = serializers.ListField(
        child=serializers.ChoiceField(choices=EVENT_CHOICES), allow_empty=False
    )
    is_active = serializers.BooleanField(required=False)

    def validate_url(self, value):
        value = value.strip()
        try:
            webhooks.resolve(value)
        except webhooks.WebhookUrlError as exc:
            raise serializers.ValidationError(str(exc)) from None
        return value

    def validate_events(self, value):
        return sorted(set(value))


class WebhookAttemptSerializer(serializers.Serializer):
    at = serializers.DateTimeField()
    status = serializers.IntegerField(allow_null=True)
    error = serializers.CharField(allow_blank=True)
    ms = serializers.IntegerField()


class WebhookDeliverySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    event_id = serializers.UUIDField()
    event_type = serializers.CharField()
    status = serializers.ChoiceField(choices=WebhookDelivery.Status.choices)
    attempts = serializers.IntegerField()
    next_attempt_at = serializers.DateTimeField(allow_null=True)
    response_status = serializers.IntegerField(allow_null=True)
    last_error = serializers.CharField(allow_blank=True)
    history = WebhookAttemptSerializer(many=True)
    payload = serializers.DictField()
    created_at = serializers.DateTimeField()
    delivered_at = serializers.DateTimeField(allow_null=True)


def _endpoint_data(endpoint: WebhookEndpoint) -> dict:
    return {
        "id": str(endpoint.id),
        "url": endpoint.url,
        "description": endpoint.description,
        "events": endpoint.events,
        "is_active": endpoint.is_active,
        "failing_since": endpoint.failing_since,
        "disabled_at": endpoint.disabled_at,
        "last_success_at": endpoint.last_success_at,
        "created_at": endpoint.created_at,
    }


def _delivery_data(delivery: WebhookDelivery) -> dict:
    pending = delivery.status == WebhookDelivery.Status.PENDING
    return {
        "id": str(delivery.id),
        "event_id": str(delivery.event_id),
        "event_type": delivery.event_type,
        "status": delivery.status,
        "attempts": delivery.attempts,
        "next_attempt_at": delivery.next_attempt_at if pending else None,
        "response_status": delivery.response_status,
        "last_error": delivery.last_error,
        "history": delivery.history,
        "payload": delivery.payload,
        "created_at": delivery.created_at,
        "delivered_at": delivery.delivered_at,
    }


def _endpoint(request, endpoint_id) -> WebhookEndpoint | None:
    tenant = current_tenant(request)
    return WebhookEndpoint.objects.for_tenant(tenant).filter(id=endpoint_id).first()


@extend_schema(
    responses={200: WebhookEventSerializer(many=True), **errors(403)},
    summary="Events that webhooks can send",
)
@api_view(["GET"])
@permission_classes(KEY_PERMISSIONS)
def webhook_events(request):
    current_tenant(request)
    return Response(
        [{"type": name, "description": text} for name, text in webhooks.EVENT_TYPES.items()]
    )


@extend_schema(
    methods=["GET"],
    responses={200: WebhookEndpointSerializer(many=True), **errors(403)},
    summary="List webhook endpoints",
)
@extend_schema(
    methods=["POST"],
    request=WebhookEndpointWriteSerializer,
    responses={201: WebhookEndpointWithSecretSerializer, **errors(400, 403)},
    summary="Add a webhook endpoint (the signing secret is returned once)",
)
@api_view(["GET", "POST"])
@permission_classes(KEY_PERMISSIONS)
def webhook_endpoints(request):
    tenant = current_tenant(request)
    if request.method == "GET":
        endpoints = WebhookEndpoint.objects.for_tenant(tenant).order_by("-created_at")
        return Response([_endpoint_data(endpoint) for endpoint in endpoints])
    serializer = WebhookEndpointWriteSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    endpoint = WebhookEndpoint.objects.create(
        organization=tenant.organization,
        url=data["url"],
        description=data.get("description", ""),
        events=data["events"],
        secret=webhooks.new_secret(),
        created_by=request.user,
    )
    return Response({**_endpoint_data(endpoint), "secret": endpoint.secret}, status=201)


@extend_schema(
    methods=["PATCH"],
    request=WebhookEndpointWriteSerializer(partial=True),
    responses={200: WebhookEndpointSerializer, **errors(400, 403, 404)},
    summary="Change a webhook endpoint (switching it on clears its failure state)",
)
@extend_schema(
    methods=["DELETE"],
    responses={204: None, **errors(403, 404)},
    summary="Delete a webhook endpoint and its deliveries",
)
@api_view(["PATCH", "DELETE"])
@permission_classes(KEY_PERMISSIONS)
def webhook_endpoint_detail(request, endpoint_id):
    endpoint = _endpoint(request, endpoint_id)
    if endpoint is None:
        return Response(NOT_FOUND, status=404)
    if request.method == "DELETE":
        endpoint.delete()
        return Response(status=204)
    serializer = WebhookEndpointWriteSerializer(data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    for field in ("url", "description", "events"):
        if field in data:
            setattr(endpoint, field, data[field])
    if "is_active" in data and data["is_active"] != endpoint.is_active:
        endpoint.is_active = data["is_active"]
        if endpoint.is_active:
            endpoint.failing_since = None
            endpoint.disabled_at = None
        else:
            endpoint.disabled_at = timezone.now()
    endpoint.save()
    return Response(_endpoint_data(endpoint))


@extend_schema(
    request=None,
    responses={200: WebhookEndpointWithSecretSerializer, **errors(403, 404)},
    summary="Replace the signing secret (the old one stops working at once)",
)
@api_view(["POST"])
@permission_classes(KEY_PERMISSIONS)
def webhook_rotate_secret(request, endpoint_id):
    endpoint = _endpoint(request, endpoint_id)
    if endpoint is None:
        return Response(NOT_FOUND, status=404)
    endpoint.secret = webhooks.new_secret()
    endpoint.save(update_fields=("secret",))
    return Response({**_endpoint_data(endpoint), "secret": endpoint.secret})


@extend_schema(
    request=None,
    responses={202: WebhookDeliverySerializer, **errors(403, 404, 409)},
    summary="Send a test event (webhook.test) to the endpoint",
)
@api_view(["POST"])
@permission_classes(KEY_PERMISSIONS)
def webhook_test(request, endpoint_id):
    endpoint = _endpoint(request, endpoint_id)
    if endpoint is None:
        return Response(NOT_FOUND, status=404)
    if not endpoint.is_active:
        return Response({"detail": "Switch the endpoint on first."}, status=409)
    with transaction.atomic():
        delivery = webhooks.send_test(endpoint)
    return Response(_delivery_data(delivery), status=202)


@extend_schema(
    responses={200: WebhookDeliverySerializer(many=True), **errors(403, 404)},
    summary="The endpoint's last 100 deliveries",
)
@api_view(["GET"])
@permission_classes(KEY_PERMISSIONS)
def webhook_deliveries(request, endpoint_id):
    endpoint = _endpoint(request, endpoint_id)
    if endpoint is None:
        return Response(NOT_FOUND, status=404)
    deliveries = endpoint.deliveries.order_by("-created_at")[:100]
    return Response([_delivery_data(delivery) for delivery in deliveries])


@extend_schema(
    request=None,
    responses={202: WebhookDeliverySerializer, **errors(403, 404, 409)},
    summary="Send a delivery again now (a new series of attempts)",
)
@api_view(["POST"])
@permission_classes(KEY_PERMISSIONS)
def webhook_delivery_retry(request, webhook_delivery_id):
    tenant = current_tenant(request)
    delivery = (
        WebhookDelivery.objects.for_tenant(tenant)
        .select_related("endpoint")
        .filter(id=webhook_delivery_id)
        .first()
    )
    if delivery is None:
        return Response({"detail": "Delivery not found."}, status=404)
    if not delivery.endpoint.is_active:
        return Response({"detail": "Switch the endpoint on first."}, status=409)
    with transaction.atomic():
        webhooks.retry(delivery)
    delivery.refresh_from_db()
    return Response(_delivery_data(delivery), status=202)
