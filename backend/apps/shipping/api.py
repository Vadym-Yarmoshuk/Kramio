"""Shipping endpoints: carriers, an order's shipments, labels, tracking, pickup points
(storefront) and carrier webhooks."""

import logging

from django.http import HttpResponse, JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from backend.apps.carts.api import _store_or_404
from backend.apps.checkout.services import shipping_method
from backend.apps.openapi import errors
from backend.apps.orders.models import Order
from backend.apps.security.ratelimit import rate_limit
from backend.apps.security.storefront import storefront_api
from backend.apps.shipping.carriers import (
    Carrier,
    CarrierError,
    CarrierService,
    InvalidWebhook,
    ShipmentRequest,
    get_carrier,
    registered_carriers,
)
from backend.apps.shipping.models import Shipment
from backend.apps.shipping.serializers import (
    CarrierSerializer,
    PickupPointSerializer,
    ShipmentCreateSerializer,
    ShipmentOptionsSerializer,
    ShipmentSerializer,
    ShipmentStatusSerializer,
)
from backend.apps.shipping.services import (
    MANUAL,
    ShipmentError,
    create_shipment,
    order_carrier,
    process_webhook,
    refresh_shipment,
    search_pickup_points,
    set_manual_status,
    shipment_summary,
)
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions

logger = logging.getLogger(__name__)
PDF = OpenApiResponse(response=OpenApiTypes.BINARY, description="application/pdf")


def _service_data(service: CarrierService) -> dict:
    return {
        "code": service.code,
        "name": service.name,
        "pickup_point": service.pickup_point,
        "parcels": [list(parcel) for parcel in service.parcels],
    }


def _carrier_data(carrier: Carrier) -> dict:
    return {
        "code": carrier.code,
        "name": carrier.name,
        "manual_status": carrier.manual_status,
        "services": [_service_data(service) for service in carrier.services()],
    }


def shipment_data(shipment: Shipment) -> dict:
    carrier = get_carrier(shipment.carrier)
    return {
        **shipment_summary(shipment),
        "parcel": shipment.parcel,
        "pickup_point": shipment.pickup_point or None,
        "failure_reason": shipment.failure_reason,
        "has_label": bool(
            carrier
            and carrier.labels
            and shipment.status not in (Shipment.Status.PENDING, Shipment.Status.FAILED)
            and carrier.label_ready(shipment)
        ),
        "manual_status": bool(carrier and carrier.manual_status),
        "events": [
            {
                "status": event.status,
                "description": event.description,
                "occurred_at": event.occurred_at.isoformat(),
            }
            for event in shipment.events.all()
        ],
    }


@extend_schema(
    responses={200: CarrierSerializer(many=True)},
    summary="Carriers for delivery methods (without the manual one)",
)
@api_view(["GET"])
@permission_classes(tenant_permissions())
def carriers(request):
    return Response(
        [_carrier_data(carrier) for carrier in registered_carriers() if carrier.code != MANUAL]
    )


def _tenant_order(request, order_id):
    return (
        Order.objects.for_tenant(current_tenant(request))
        .select_related("store")
        .filter(pk=order_id)
        .first()
    )


def _tenant_shipment(request, shipment_id):
    return (
        Shipment.objects.for_tenant(current_tenant(request))
        .select_related("order")
        .filter(pk=shipment_id)
        .first()
    )


def _not_found(what: str) -> Response:
    return Response({"detail": f"{what} not found."}, status=status.HTTP_404_NOT_FOUND)


@extend_schema(
    responses={200: ShipmentOptionsSerializer, **errors(404)},
    summary="How shipments of the order are created (carrier, service, parcel sizes)",
)
@api_view(["GET"])
@permission_classes(tenant_permissions())
def order_shipment_options(request, order_id):
    order = _tenant_order(request, order_id)
    if order is None:
        return _not_found("Order")
    try:
        carrier, service = order_carrier(order)
    except ShipmentError as exc:
        return Response({"carrier": None, "service": None, "available": False, "reason": str(exc)})
    available = carrier.is_available(order.store)
    return Response(
        {
            "carrier": _carrier_data(carrier),
            "service": _service_data(service),
            "available": available,
            "reason": "" if available else f"{carrier.name} is not set up for this store.",
        }
    )


@extend_schema(
    methods=["GET"],
    responses={200: ShipmentSerializer(many=True), **errors(404)},
    summary="The order's shipments",
)
@extend_schema(
    methods=["POST"],
    request=ShipmentCreateSerializer,
    responses={201: ShipmentSerializer, **errors(400, 403, 404, 409)},
    summary="Create a shipment of the order at its carrier",
    description="A carrier refusal returns 201 with status `failed` and the reason.",
)
@api_view(["GET", "POST"])
@permission_classes(tenant_permissions(Capability.MANAGE_ORDERS))
def order_shipments(request, order_id):
    order = _tenant_order(request, order_id)
    if order is None:
        return _not_found("Order")
    if request.method == "GET":
        shipments = order.shipments.prefetch_related("events")
        return Response([shipment_data(shipment) for shipment in shipments])
    serializer = ShipmentCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        shipment = create_shipment(
            order, actor=request.user, request=ShipmentRequest(**serializer.validated_data)
        )
    except ShipmentError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
    return Response(shipment_data(shipment), status=status.HTTP_201_CREATED)


@extend_schema(responses={200: PDF, **errors(404, 409)}, summary="The shipment's label as PDF")
@api_view(["GET"])
@permission_classes(tenant_permissions())
def shipment_label(request, shipment_id):
    shipment = _tenant_shipment(request, shipment_id)
    if shipment is None:
        return _not_found("Shipment")
    carrier = get_carrier(shipment.carrier)
    if carrier is None or not shipment_data(shipment)["has_label"]:
        return Response({"detail": "This shipment has no label."}, status=404)
    try:
        content = carrier.label(shipment)
    except CarrierError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
    if not content:
        return Response({"detail": "This shipment has no label."}, status=404)
    name = (shipment.tracking_number or str(shipment.id)).replace("/", "-")
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="label-{name}.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response


@extend_schema(
    request=None,
    responses={200: ShipmentSerializer, **errors(403, 404)},
    summary="Read the shipment's tracking from the carrier now",
)
@api_view(["POST"])
@permission_classes(tenant_permissions(Capability.MANAGE_ORDERS))
def shipment_refresh(request, shipment_id):
    shipment = _tenant_shipment(request, shipment_id)
    if shipment is None:
        return _not_found("Shipment")
    refresh_shipment(shipment)
    shipment.refresh_from_db()
    return Response(shipment_data(shipment))


@extend_schema(
    request=ShipmentStatusSerializer,
    responses={200: ShipmentSerializer, **errors(400, 403, 404, 409)},
    summary="Set the status of a shipment without carrier tracking",
)
@api_view(["POST"])
@permission_classes(tenant_permissions(Capability.MANAGE_ORDERS))
def shipment_status(request, shipment_id):
    shipment = _tenant_shipment(request, shipment_id)
    if shipment is None:
        return _not_found("Shipment")
    serializer = ShipmentStatusSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        set_manual_status(shipment, serializer.validated_data["status"])
    except ShipmentError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
    shipment.refresh_from_db()
    return Response(shipment_data(shipment))


@extend_schema(
    parameters=[
        OpenApiParameter("method", str, required=True, description="Delivery method code"),
        OpenApiParameter("q", str, required=True, description="City, postal code or point"),
    ],
    responses={200: PickupPointSerializer(many=True), **errors(404, 429)},
    summary="Search pickup points of a delivery method",
    tags=["storefront"],
)
@storefront_api(["GET"])
@rate_limit("pickup_points", methods=("GET",))
def pickup_points(request, store_id):
    store = _store_or_404(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    method = shipping_method(store, request.GET.get("method", ""))
    if method is None:
        return JsonResponse({"detail": "Delivery method not found."}, status=404)
    query = request.GET.get("q", "")[:100]
    try:
        points = search_pickup_points(store, method, query)
    except CarrierError as exc:
        return JsonResponse({"detail": str(exc)}, status=502)
    return JsonResponse(points, safe=False)


@extend_schema(
    methods=["GET"],
    responses={
        200: inline_serializer(
            name="ShippingWebhookCheck", fields={"ok": serializers.BooleanField()}
        ),
        **errors(404),
    },
    summary="Answer a carrier's address check",
    description="Some carriers (InPost) check the webhook address with a GET request.",
    tags=["shipping"],
)
@extend_schema(
    methods=["POST"],
    request=OpenApiTypes.OBJECT,
    responses={
        200: inline_serializer(
            name="ShippingWebhookReceived", fields={"changed": serializers.IntegerField()}
        ),
        **errors(400, 404),
    },
    summary="Receive tracking updates from a carrier",
    description="The carrier's adapter verifies the request. Each update is applied once.",
    tags=["shipping"],
)
@api_view(["GET", "POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([])  # carriers retry on their own schedule; the adapter guards access
def carrier_webhook(request, carrier_code):
    carrier = get_carrier(carrier_code)
    if carrier is None:
        return Response({"detail": "Unknown carrier."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "GET":
        return Response({"ok": True})
    try:
        changed = process_webhook(carrier, request._request)
    except InvalidWebhook as exc:
        logger.warning(
            "Rejected shipping webhook", extra={"carrier": carrier_code, "reason": str(exc)}
        )
        return Response({"detail": "Invalid webhook."}, status=status.HTTP_400_BAD_REQUEST)
    return Response({"changed": changed})
