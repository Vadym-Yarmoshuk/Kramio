"""CSV import and export in the panel (plan U3.13). Guide: docs/guides/csv-import-export.md."""

from __future__ import annotations

import uuid
from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from backend.apps.catalog.inventory_models import Warehouse
from backend.apps.exchange import orders as order_csv
from backend.apps.exchange import products as product_csv
from backend.apps.exchange import stock as stock_csv
from backend.apps.exchange.csvio import CsvError, Report, csv_response, delimiter_from, read_table
from backend.apps.exchange.models import Transfer
from backend.apps.openapi import errors
from backend.apps.orders.models import Order
from backend.apps.stores.models import Store
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import ALL_METHODS, TenantMember, allows

CSV = OpenApiResponse(response=OpenApiTypes.BINARY, description="text/csv (UTF-8 with BOM)")
DELIMITER = OpenApiParameter(
    "delimiter",
    str,
    enum=["comma", "semicolon"],
    description="Cell separator; with semicolon, decimals use a comma (Excel in Polish).",
)


class ImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    dry_run = serializers.BooleanField(
        default=True, help_text="Check the file without saving (the default)."
    )


class ProductImportUploadSerializer(ImportUploadSerializer):
    store_id = serializers.UUIDField()


class StockImportUploadSerializer(ImportUploadSerializer):
    reason = serializers.CharField(max_length=200, required=False, allow_blank=True)


class ImportErrorSerializer(serializers.Serializer):
    row = serializers.IntegerField(help_text="Row in the file; 1 is the header row.")
    column = serializers.CharField(allow_blank=True)
    message = serializers.CharField()


# Built with inline_serializer: a declared field named `errors` would hide Serializer.errors.
ImportReportSerializer = inline_serializer(
    name="ImportReport",
    fields={
        "applied": serializers.BooleanField(help_text="True when the rows were saved."),
        "rows": serializers.IntegerField(),
        "totals": serializers.DictField(child=serializers.IntegerField()),
        "error_count": serializers.IntegerField(),
        "errors": ImportErrorSerializer(many=True, help_text="The first 200 errors."),
    },
)


class TransferSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=Transfer.Kind.choices)
    direction = serializers.ChoiceField(choices=Transfer.Direction.choices)
    store = serializers.CharField(allow_null=True)
    user = serializers.EmailField(allow_null=True)
    filename = serializers.CharField(allow_blank=True)
    details = serializers.DictField()
    rows = serializers.IntegerField()
    created_at = serializers.DateTimeField()


def _stamp() -> str:
    return timezone.localdate().strftime("%Y%m%d")


def _uuid(value) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


def _run_import(request, upload, *, dry_run, kind, store, importer, required=()):
    """Read the file and run `importer(table, report, write=...)` in one transaction that
    is rolled back for a check or after an error, so all rows are saved or none."""
    try:
        table = read_table(upload, required=required)
    except CsvError as exc:
        return Response({"detail": str(exc)}, status=400)
    report = Report(rows=len(table.rows))
    tenant = current_tenant(request)
    try:
        with transaction.atomic():
            importer(table, report, write=not dry_run)
            applied = not dry_run and report.error_count == 0
            if applied:
                Transfer.objects.create(
                    organization_id=tenant.organization_id,
                    store=store,
                    user=request.user,
                    kind=kind,
                    direction=Transfer.Direction.IMPORT,
                    filename=(upload.name or "")[:255],
                    details=report.totals,
                    rows=report.rows,
                )
            else:
                transaction.set_rollback(True)
    except IntegrityError:
        return Response(
            {"detail": "Another change saved the same data at the same time. Try again."},
            status=409,
        )
    return Response(report.data(applied=applied))


def _log_export(request, *, kind, store=None, details=None, rows=0) -> None:
    Transfer.objects.create(
        organization_id=current_tenant(request).organization_id,
        store=store,
        user=request.user,
        kind=kind,
        direction=Transfer.Direction.EXPORT,
        details=details or {},
        rows=rows,
    )


# --- Products ------------------------------------------------------------------------------


@extend_schema(
    parameters=[OpenApiParameter("store_id", str, required=True), DELIMITER],
    responses={200: CSV, **errors(400, 404)},
    summary="Export a store's products as CSV (one row per variant)",
)
@api_view(["GET"])
@permission_classes([TenantMember])
def export_products(request):
    tenant = current_tenant(request)
    store_id = _uuid(request.query_params.get("store_id"))
    if store_id is None:
        return Response({"store_id": "Provide a valid store ID."}, status=400)
    store = Store.objects.for_tenant(tenant).filter(id=store_id).first()
    if store is None:
        return Response({"detail": "Store not found."}, status=404)
    columns, rows = product_csv.export_products(store)
    _log_export(request, kind=Transfer.Kind.PRODUCTS, store=store, rows=len(rows))
    return csv_response(
        f"products-{store.slug}-{_stamp()}.csv",
        columns,
        rows,
        delimiter_from(request.query_params.get("delimiter")),
    )


@extend_schema(
    request={"multipart/form-data": ProductImportUploadSerializer},
    responses={200: ImportReportSerializer, **errors(400, 403, 404, 409)},
    summary="Check or import products from CSV (create and update by SKU)",
)
@api_view(["POST"])
@permission_classes([TenantMember, allows(Capability.MANAGE_CATALOG)])
@parser_classes([MultiPartParser, FormParser])
def import_products(request):
    tenant = current_tenant(request)
    serializer = ProductImportUploadSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    store = Store.objects.for_tenant(tenant).filter(id=data["store_id"]).first()
    if store is None:
        return Response({"detail": "Store not found."}, status=404)
    return _run_import(
        request,
        data["file"],
        dry_run=data["dry_run"],
        kind=Transfer.Kind.PRODUCTS,
        store=store,
        required=("sku",),
        importer=lambda table, report, write: product_csv.import_products(
            store, request.user, table, report, write=write
        ),
    )


# --- Stock ---------------------------------------------------------------------------------


@extend_schema(
    parameters=[OpenApiParameter("warehouse_id", str, description="One warehouse only"), DELIMITER],
    responses={200: CSV, **errors(400, 404)},
    summary="Export stock per SKU and warehouse as CSV",
)
@api_view(["GET"])
@permission_classes([TenantMember])
def export_stock(request):
    tenant = current_tenant(request)
    warehouse = None
    if request.query_params.get("warehouse_id"):
        warehouse_id = _uuid(request.query_params["warehouse_id"])
        if warehouse_id is None:
            return Response({"warehouse_id": "Provide a valid warehouse ID."}, status=400)
        warehouse = Warehouse.objects.for_tenant(tenant).filter(id=warehouse_id).first()
        if warehouse is None:
            return Response({"detail": "Warehouse not found."}, status=404)
    columns, rows = stock_csv.export_stock(tenant, warehouse)
    details = {"warehouse": warehouse.name} if warehouse else {}
    _log_export(request, kind=Transfer.Kind.STOCK, details=details, rows=len(rows))
    return csv_response(
        f"stock-{_stamp()}.csv",
        columns,
        rows,
        delimiter_from(request.query_params.get("delimiter")),
    )


@extend_schema(
    request={"multipart/form-data": StockImportUploadSerializer},
    responses={200: ImportReportSerializer, **errors(400, 403, 409)},
    summary="Check or import stock quantities from CSV (audited as stock movements)",
)
@api_view(["POST"])
@permission_classes([TenantMember, allows(Capability.ADJUST_STOCK)])
@parser_classes([MultiPartParser, FormParser])
def import_stock(request):
    tenant = current_tenant(request)
    serializer = StockImportUploadSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    reason = data.get("reason", "").strip()
    reason = f"CSV import: {reason}" if reason else "CSV import"
    return _run_import(
        request,
        data["file"],
        dry_run=data["dry_run"],
        kind=Transfer.Kind.STOCK,
        store=None,
        required=stock_csv.REQUIRED,
        importer=lambda table, report, write: stock_csv.import_stock(
            tenant, request.user, table, report, reason=reason, write=write
        ),
    )


# --- Orders --------------------------------------------------------------------------------


@extend_schema(
    parameters=[
        OpenApiParameter("store_id", str),
        OpenApiParameter("status", str, enum=Order.Status.values),
        OpenApiParameter("payment_status", str, enum=Order.PaymentStatus.values),
        OpenApiParameter("created_from", OpenApiTypes.DATE, description="First day (inclusive)"),
        OpenApiParameter("created_to", OpenApiTypes.DATE, description="Last day (inclusive)"),
        DELIMITER,
    ],
    responses={200: CSV, **errors(400, 403, 404)},
    summary="Export orders as CSV, with buyers' personal data (recorded in the history)",
)
@api_view(["GET"])
@permission_classes([TenantMember, allows(Capability.MANAGE_ORDERS, methods=ALL_METHODS)])
def export_orders(request):
    tenant = current_tenant(request)
    params = request.query_params
    queryset = Order.objects.for_tenant(tenant)
    details: dict[str, str] = {}
    store = None
    if params.get("store_id"):
        store_id = _uuid(params["store_id"])
        if store_id is None:
            return Response({"store_id": "Provide a valid store ID."}, status=400)
        store = Store.objects.for_tenant(tenant).filter(id=store_id).first()
        if store is None:
            return Response({"detail": "Store not found."}, status=404)
        queryset = queryset.filter(store=store)
    for field, choices in (
        ("status", Order.Status.values),
        ("payment_status", Order.PaymentStatus.values),
    ):
        value = params.get(field)
        if value:
            if value not in choices:
                return Response({field: "Choose a valid value."}, status=400)
            queryset = queryset.filter(**{field: value})
            details[field] = value
    for field, lookup in (("created_from", "gte"), ("created_to", "lte")):
        value = params.get(field)
        if value:
            try:
                day = date.fromisoformat(value)
            except ValueError:
                return Response({field: "Use a date such as 2026-01-31."}, status=400)
            queryset = queryset.filter(**{f"created_at__date__{lookup}": day})
            details[field] = day.isoformat()
    queryset = queryset.order_by("created_at", "id")
    _log_export(
        request, kind=Transfer.Kind.ORDERS, store=store, details=details, rows=queryset.count()
    )
    return csv_response(
        f"orders-{_stamp()}.csv",
        order_csv.COLUMNS,
        order_csv.order_rows(queryset),
        delimiter_from(params.get("delimiter")),
    )


# --- History -------------------------------------------------------------------------------


@extend_schema(
    responses={200: TransferSerializer(many=True), **errors(403)},
    summary="The last 100 imports and exports (owners and admins)",
)
@api_view(["GET"])
@permission_classes([TenantMember, allows(Capability.MANAGE_MEMBERS, methods=ALL_METHODS)])
def history(request):
    tenant = current_tenant(request)
    transfers = (
        Transfer.objects.for_tenant(tenant)
        .select_related("store", "user")
        .order_by("-created_at")[:100]
    )
    return Response(
        [
            {
                "id": str(transfer.id),
                "kind": transfer.kind,
                "direction": transfer.direction,
                "store": transfer.store.name if transfer.store else None,
                "user": transfer.user.email if transfer.user else None,
                "filename": transfer.filename,
                "details": transfer.details,
                "rows": transfer.rows,
                "created_at": transfer.created_at,
            }
            for transfer in transfers
        ]
    )
