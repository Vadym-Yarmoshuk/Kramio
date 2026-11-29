"""Invoice endpoints: the store's seller settings, an order's invoice, its corrections
and their PDFs."""

from django.http import HttpResponse, JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.invoices import pdf
from backend.apps.invoices.models import Invoice, InvoiceCorrection, InvoiceSettings
from backend.apps.invoices.services import InvoiceError, invoice_settings, issue_invoice
from backend.apps.openapi import errors
from backend.apps.orders.models import Order
from backend.apps.security.storefront import storefront_api
from backend.apps.stores.api import STORE_PERMISSIONS, tenant_store_or_none
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions

PDF = OpenApiResponse(response=OpenApiTypes.BINARY, description="application/pdf")


class InvoiceSettingsSerializer(serializers.ModelSerializer):
    number_prefix = serializers.RegexField(
        r"^[A-Za-z0-9-]{1,20}$",
        error_messages={"invalid": "Use up to 20 letters, digits or -."},
        required=False,
    )
    correction_prefix = serializers.RegexField(
        r"^[A-Za-z0-9-]{1,20}$",
        error_messages={"invalid": "Use up to 20 letters, digits or -."},
        required=False,
    )
    complete = serializers.BooleanField(
        read_only=True, help_text="Seller name, address and tax ID are filled in."
    )

    class Meta:
        model = InvoiceSettings
        fields = (
            "seller_name",
            "seller_address",
            "seller_tax_id",
            "place_of_issue",
            "number_prefix",
            "correction_prefix",
            "footer",
            "complete",
            "updated_at",
        )
        read_only_fields = ("updated_at",)

    def validate(self, attrs):
        invoice = attrs.get("number_prefix", getattr(self.instance, "number_prefix", "FV"))
        correction = attrs.get(
            "correction_prefix", getattr(self.instance, "correction_prefix", "KOR")
        )
        if invoice.upper() == correction.upper():
            raise serializers.ValidationError(
                {"correction_prefix": "Use a prefix different from the invoices' prefix."}
            )
        return attrs


class CorrectionSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceCorrection
        fields = ("id", "number", "issue_date", "total_gross", "reason", "created_at")


class InvoiceSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = (
            "id",
            "number",
            "issue_date",
            "sale_date",
            "total_gross",
            "currency",
            "corrections",
            "created_at",
        )

    corrections = CorrectionSummarySerializer(many=True, read_only=True)


def pdf_response(document: Invoice | InvoiceCorrection) -> HttpResponse:
    content = (
        pdf.render_correction(document)
        if isinstance(document, InvoiceCorrection)
        else pdf.render(document)
    )
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{pdf.filename(document)}"'
    response["Cache-Control"] = "private, no-store"
    return response


@extend_schema(
    request=InvoiceSettingsSerializer,
    responses={200: InvoiceSettingsSerializer, **errors(400, 403, 404)},
    summary="Get or update a store's invoice settings (the seller)",
)
@api_view(["GET", "PATCH"])
@permission_classes(STORE_PERMISSIONS)
def store_invoice_settings(request, store_id):
    store = tenant_store_or_none(request, store_id)
    if store is None:
        return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
    settings_row = invoice_settings(store)
    if request.method == "GET":
        return Response(InvoiceSettingsSerializer(settings_row).data)
    serializer = InvoiceSettingsSerializer(settings_row, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)


def _tenant_order(request, order_id):
    return Order.objects.for_tenant(current_tenant(request)).filter(pk=order_id).first()


@extend_schema(
    methods=["GET"],
    responses={200: InvoiceSummarySerializer, **errors(404)},
    summary="The order's invoice",
)
@extend_schema(
    methods=["POST"],
    request=None,
    responses={
        201: InvoiceSummarySerializer,
        200: InvoiceSummarySerializer,
        **errors(403, 404, 409),
    },
    summary="Issue the invoice of a paid order",
    description="Repeating the call returns the existing invoice (200).",
)
@api_view(["GET", "POST"])
@permission_classes(tenant_permissions(Capability.RECORD_PAYMENTS))
def order_invoice(request, order_id):
    order = _tenant_order(request, order_id)
    if order is None:
        return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "GET":
        invoice = Invoice.objects.filter(order=order).first()
        if invoice is None:
            return Response({"detail": "No invoice yet."}, status=status.HTTP_404_NOT_FOUND)
        return Response(InvoiceSummarySerializer(invoice).data)
    try:
        invoice, created = issue_invoice(order, actor=request.user)
    except InvoiceError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
    return Response(
        InvoiceSummarySerializer(invoice).data,
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@extend_schema(responses={200: PDF, **errors(404)}, summary="The order's invoice as PDF")
@api_view(["GET"])
@permission_classes(tenant_permissions())
def order_invoice_pdf(request, order_id):
    order = _tenant_order(request, order_id)
    invoice = Invoice.objects.filter(order=order).first() if order else None
    if invoice is None:
        return Response({"detail": "No invoice yet."}, status=status.HTTP_404_NOT_FOUND)
    return pdf_response(invoice)


def _correction(order, correction_id):
    if order is None:
        return None
    return (
        InvoiceCorrection.objects.select_related("invoice")
        .filter(invoice__order=order, pk=correction_id)
        .first()
    )


@extend_schema(responses={200: PDF, **errors(404)}, summary="A correction invoice as PDF")
@api_view(["GET"])
@permission_classes(tenant_permissions())
def order_correction_pdf(request, order_id, correction_id):
    correction = _correction(_tenant_order(request, order_id), correction_id)
    if correction is None:
        return Response({"detail": "Correction not found."}, status=status.HTTP_404_NOT_FOUND)
    return pdf_response(correction)


@extend_schema(
    parameters=[OpenApiParameter("X-Order-Token", str, OpenApiParameter.HEADER, required=True)],
    responses={200: PDF, **errors(404)},
    summary="The guest order's invoice as PDF",
    tags=["storefront"],
)
@storefront_api(["GET"])
def guest_invoice_pdf(request, store_id, order_id):
    from backend.apps.checkout.api import _guest_order  # checkout's token check

    order = _guest_order(request, store_id, order_id)
    invoice = Invoice.objects.filter(order=order).first() if order else None
    if invoice is None:
        return JsonResponse({"detail": "Invoice not found."}, status=404)
    return pdf_response(invoice)


@extend_schema(
    parameters=[OpenApiParameter("X-Order-Token", str, OpenApiParameter.HEADER, required=True)],
    responses={200: PDF, **errors(404)},
    summary="A correction invoice of the guest order as PDF",
    tags=["storefront"],
)
@storefront_api(["GET"])
def guest_correction_pdf(request, store_id, order_id, correction_id):
    from backend.apps.checkout.api import _guest_order  # checkout's token check

    correction = _correction(_guest_order(request, store_id, order_id), correction_id)
    if correction is None:
        return JsonResponse({"detail": "Correction not found."}, status=404)
    return pdf_response(correction)
