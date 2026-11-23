from urllib.parse import quote

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers, status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from backend.apps.catalog.api import CATALOG_PERMISSIONS
from backend.apps.catalog.media import STORAGE_ERRORS, stream_body, stream_object
from backend.apps.catalog.models import Product
from backend.apps.catalog.object_storage import get_private_object
from backend.apps.checkout.api import _guest_order
from backend.apps.digital.models import DigitalAsset, DigitalDelivery
from backend.apps.digital.serializers import (
    DeliveryActionSerializer,
    DigitalAssetFileSerializer,
    DigitalAssetSerializer,
    DigitalAssetUpdateSerializer,
    DigitalAssetUploadSerializer,
    DigitalDeliveryDetailSerializer,
    DigitalDeliverySerializer,
    DownloadLinkSerializer,
    PublicDownloadSerializer,
)
from backend.apps.digital.services import (
    DownloadUnavailable,
    StorageUnavailable,
    change_delivery,
    check_available,
    create_asset,
    delivery_from_token,
    grant_for_order,
    issue_link,
    record_download,
    remove_asset,
    replace_file,
)
from backend.apps.openapi import errors
from backend.apps.orders.models import Order
from backend.apps.security.ratelimit import client_ip, rate_limit
from backend.apps.security.storefront import storefront_api
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions

ORDER_PERMISSIONS = tenant_permissions(Capability.MANAGE_ORDERS)
STORAGE_DOWN = {"detail": "File storage is unavailable. Try again later."}


def _not_found(what):
    return Response({"detail": f"{what} not found."}, status=status.HTTP_404_NOT_FOUND)


def _attachment(response, filename):
    response["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    return response


def _asset_payload(asset):
    return DigitalAssetSerializer(asset).data


# --- Merchant panel: files -----------------------------------------------------------


@extend_schema(
    methods=["GET"],
    responses={200: DigitalAssetSerializer(many=True), **errors(404)},
    summary="List a digital product's files",
)
@extend_schema(
    methods=["POST"],
    request={"multipart/form-data": DigitalAssetUploadSerializer},
    responses={201: DigitalAssetSerializer, **errors(400, 403, 404, 503)},
    summary="Upload a file for a digital product",
)
@api_view(["GET", "POST"])
@permission_classes(CATALOG_PERMISSIONS)
@parser_classes([MultiPartParser, FormParser])
def product_digital_assets(request, product_id):
    tenant = current_tenant(request)
    product = Product.objects.for_tenant(tenant).filter(pk=product_id).first()
    if product is None:
        return _not_found("Product")
    if request.method == "GET":
        assets = DigitalAsset.objects.for_tenant(tenant).filter(product=product)
        return Response(DigitalAssetSerializer(assets, many=True).data)

    if product.product_type != Product.Type.DIGITAL:
        return Response(
            {"detail": "Files can be added only to digital products."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    serializer = DigitalAssetUploadSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    try:
        asset = create_asset(
            product,
            data["file"],
            name=data.get("name", "").strip(),
            download_limit=data.get("download_limit", 5),
            access_days=data.get("access_days", 30),
            actor=request.user,
        )
    except StorageUnavailable:
        return Response(STORAGE_DOWN, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response(_asset_payload(asset), status=status.HTTP_201_CREATED)


@extend_schema(
    methods=["PATCH"],
    request=DigitalAssetUpdateSerializer,
    responses={200: DigitalAssetSerializer, **errors(400, 403, 404)},
    summary="Rename a file, change its delivery policy, or archive it",
)
@extend_schema(
    methods=["DELETE"],
    responses={
        200: inline_serializer(
            "DigitalAssetRemoved",
            {"result": serializers.ChoiceField(choices=("deleted", "archived"))},
        ),
        **errors(403, 404),
    },
    summary="Delete a file nobody bought, or archive it (buyers keep access)",
)
@api_view(["PATCH", "DELETE"])
@permission_classes(CATALOG_PERMISSIONS)
@parser_classes([JSONParser])
def digital_asset_detail(request, asset_id):
    tenant = current_tenant(request)
    asset = DigitalAsset.objects.for_tenant(tenant).filter(pk=asset_id).first()
    if asset is None:
        return _not_found("File")
    if request.method == "DELETE":
        return Response({"result": remove_asset(asset)})

    serializer = DigitalAssetUpdateSerializer(data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    for field, value in serializer.validated_data.items():
        setattr(asset, field, value)
    asset.save()
    return Response(_asset_payload(asset))


@extend_schema(
    methods=["GET"],
    responses={
        (200, "application/octet-stream"): OpenApiResponse(
            OpenApiTypes.BINARY, description="The current version of the file"
        ),
        **errors(404, 503),
    },
    summary="Download a file (members only)",
)
@extend_schema(
    methods=["POST"],
    request={"multipart/form-data": DigitalAssetFileSerializer},
    responses={200: DigitalAssetSerializer, **errors(400, 403, 404, 503)},
    summary="Upload a new version of a file; buyers get the new version",
)
@api_view(["GET", "POST"])
@permission_classes(CATALOG_PERMISSIONS)
@parser_classes([MultiPartParser, FormParser])
def digital_asset_file(request, asset_id):
    tenant = current_tenant(request)
    asset = (
        DigitalAsset.objects.for_tenant(tenant)
        .filter(pk=asset_id)
        .select_related("product")
        .first()
    )
    if asset is None:
        return _not_found("File")
    if request.method == "GET":
        try:
            response = stream_object(
                storage_key=asset.storage_key,
                content_type=asset.content_type,
                size_bytes=asset.size_bytes,
                cache_control="private, no-store",
            )
        except STORAGE_ERRORS:
            return Response(STORAGE_DOWN, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return _attachment(response, asset.original_filename)

    serializer = DigitalAssetFileSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        asset = replace_file(asset, serializer.validated_data["file"])
    except StorageUnavailable:
        return Response(STORAGE_DOWN, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response(_asset_payload(asset))


# --- Merchant panel: deliveries ------------------------------------------------------


def _deliveries(tenant):
    return DigitalDelivery.objects.for_tenant(tenant).select_related("asset", "order", "order_item")


@extend_schema(
    methods=["GET"],
    responses={200: DigitalDeliverySerializer(many=True), **errors(404)},
    summary="Digital deliveries of an order",
)
@extend_schema(
    methods=["POST"],
    request=None,
    responses={200: DigitalDeliverySerializer(many=True), **errors(403, 404, 409)},
    summary="Grant files that the paid order does not have yet (for example, added later)",
)
@api_view(["GET", "POST"])
@permission_classes(ORDER_PERMISSIONS)
def order_digital_deliveries(request, order_id):
    tenant = current_tenant(request)
    order = Order.objects.for_tenant(tenant).filter(pk=order_id).first()
    if order is None:
        return _not_found("Order")
    if request.method == "POST":
        if order.source != Order.Source.CHECKOUT:
            return Response(
                {"detail": "Digital delivery is available for storefront orders."},
                status=status.HTTP_409_CONFLICT,
            )
        grant_for_order(order)
    deliveries = _deliveries(tenant).filter(order=order)
    return Response(DigitalDeliverySerializer(deliveries, many=True).data)


@extend_schema(
    methods=["GET"],
    responses={200: DigitalDeliveryDetailSerializer, **errors(404)},
    summary="A delivery with its download history",
)
@extend_schema(
    methods=["PATCH"],
    request=DeliveryActionSerializer,
    responses={200: DigitalDeliveryDetailSerializer, **errors(400, 403, 404)},
    summary="Revoke, restore, or renew a delivery (renew resets the counter and period)",
)
@api_view(["GET", "PATCH"])
@permission_classes(ORDER_PERMISSIONS)
def digital_delivery_detail(request, delivery_id):
    tenant = current_tenant(request)
    delivery = _deliveries(tenant).filter(pk=delivery_id).first()
    if delivery is None:
        return _not_found("Delivery")
    if request.method == "PATCH":
        serializer = DeliveryActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_delivery(delivery, serializer.validated_data["action"])
        delivery = _deliveries(tenant).get(pk=delivery.pk)
    return Response(DigitalDeliveryDetailSerializer(delivery).data)


# --- Storefront ----------------------------------------------------------------------

ORDER_TOKEN = OpenApiParameter("X-Order-Token", str, OpenApiParameter.HEADER, required=True)


def _buyer_deliveries(order):
    return (
        DigitalDelivery.objects.filter(order=order)
        .select_related("asset", "order")
        .order_by("created_at")
    )


@extend_schema(
    parameters=[ORDER_TOKEN],
    responses={200: PublicDownloadSerializer(many=True), **errors(404)},
    summary="Files the buyer can download for an order",
    tags=["storefront"],
)
@storefront_api(["GET"])
def guest_order_downloads(request, store_id, order_id):
    order = _guest_order(request, store_id, order_id)
    if order is None:
        return _not_found("Order")
    return Response(PublicDownloadSerializer(_buyer_deliveries(order), many=True).data)


@rate_limit("sensitive")
@extend_schema(
    parameters=[ORDER_TOKEN],
    request=None,
    responses={200: DownloadLinkSerializer, **errors(403, 404, 429)},
    summary="A short-lived download link (each use counts as one download)",
    tags=["storefront"],
)
@storefront_api(["POST"])
def guest_download_link(request, store_id, order_id, delivery_id):
    order = _guest_order(request, store_id, order_id)
    delivery = _buyer_deliveries(order).filter(pk=delivery_id).first() if order else None
    if delivery is None:
        return _not_found("Download")
    try:
        url, expires_at = issue_link(delivery)
    except DownloadUnavailable as exc:
        return Response(exc.as_dict(), status=status.HTTP_403_FORBIDDEN)
    return Response(DownloadLinkSerializer({"url": url, "expires_at": expires_at}).data)


@rate_limit("sensitive", methods=("GET",))
@extend_schema(
    responses={
        (200, "application/octet-stream"): OpenApiResponse(
            OpenApiTypes.BINARY, description="The file"
        ),
        **errors(403, 404, 429, 503),
    },
    summary="Download a file with a signed link",
    tags=["storefront"],
)
@storefront_api(["GET"])
def signed_download(request, token):
    delivery = delivery_from_token(token)
    if delivery is None:
        return Response(
            {"detail": "This download link is invalid or has expired. Open the order page again."},
            status=status.HTTP_404_NOT_FOUND,
        )
    try:
        check_available(delivery)
        # Open the file first: a storage failure must not use up a download.
        body = get_private_object(delivery.asset.storage_key)["Body"]
    except DownloadUnavailable as exc:
        return Response(exc.as_dict(), status=status.HTTP_403_FORBIDDEN)
    except STORAGE_ERRORS:
        return Response(STORAGE_DOWN, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    try:
        record_download(
            delivery,
            ip=client_ip(request),
            user_agent=request.headers.get("User-Agent", ""),
        )
    except DownloadUnavailable as exc:  # used up by a parallel request
        body.close()
        return Response(exc.as_dict(), status=status.HTTP_403_FORBIDDEN)
    except BaseException:
        body.close()
        raise
    asset = delivery.asset  # the version whose file is open
    response = stream_body(
        body,
        content_type="application/octet-stream",
        size_bytes=asset.size_bytes,
        cache_control="private, no-store",
    )
    return _attachment(response, asset.original_filename)
