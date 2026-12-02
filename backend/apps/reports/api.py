"""Sales reports and their CSV export (plan U3.18)."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from backend.apps.exchange.api import CSV, DELIMITER
from backend.apps.exchange.csvio import csv_response, delimiter_from
from backend.apps.openapi import errors
from backend.apps.reports.services import (
    GROUPS,
    MAX_DAYS,
    payments_report,
    periods_report,
    products_report,
)
from backend.apps.stores.models import Store
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import ALL_METHODS, TenantMember, allows

REPORTS = ("periods", "products", "payments")
DEFAULT_DAYS = 30
# Reading a report needs the capability too (not only writes).
PERMISSIONS: list[type[BasePermission]] = [
    TenantMember,
    allows(Capability.VIEW_REPORTS, methods=ALL_METHODS),
]
RANGE = [
    OpenApiParameter("store_id", str, required=True),
    OpenApiParameter(
        "created_from", OpenApiTypes.DATE, description="First day (inclusive); default 30 days ago"
    ),
    OpenApiParameter(
        "created_to", OpenApiTypes.DATE, description="Last day (inclusive); default today"
    ),
]
GROUP = OpenApiParameter("group", str, enum=list(GROUPS), description="Default: day")


class ReportQuerySerializer(serializers.Serializer):
    store_id = serializers.UUIDField()
    created_from = serializers.DateField(required=False)
    created_to = serializers.DateField(required=False)
    group = serializers.ChoiceField(choices=GROUPS, default="day")
    report = serializers.ChoiceField(choices=REPORTS, required=False)


def _money():
    return serializers.DecimalField(max_digits=14, decimal_places=2)


class SalesTotalsSerializer(serializers.Serializer):
    orders = serializers.IntegerField()
    net = _money()
    vat = _money()
    gross = _money()
    refunds = _money()
    after_refunds = _money()


class PeriodRowSerializer(SalesTotalsSerializer):
    period = serializers.DateField(help_text="First day of the day, week or month")


class PaymentRowSerializer(SalesTotalsSerializer):
    provider = serializers.CharField(help_text="Provider code; empty: no payment in the system")
    name = serializers.CharField(help_text="The provider's name; empty with an empty code")


class ProductTotalsSerializer(serializers.Serializer):
    quantity = serializers.IntegerField()
    net = _money()
    vat = _money()
    gross = _money()


class ProductRowSerializer(ProductTotalsSerializer):
    variant_id = serializers.UUIDField()
    sku = serializers.CharField()
    product_name = serializers.CharField()


class ReportRangeSerializer(serializers.Serializer):
    store_id = serializers.UUIDField()
    currency = serializers.CharField()
    created_from = serializers.DateField()
    created_to = serializers.DateField()


class PeriodReportSerializer(ReportRangeSerializer):
    group = serializers.ChoiceField(choices=GROUPS)
    totals = SalesTotalsSerializer()
    rows = PeriodRowSerializer(many=True)


class PaymentReportSerializer(ReportRangeSerializer):
    totals = SalesTotalsSerializer()
    rows = PaymentRowSerializer(many=True)


class ProductReportSerializer(ReportRangeSerializer):
    totals = ProductTotalsSerializer()
    rows = ProductRowSerializer(many=True)


class ReportError(Exception):
    def __init__(self, status: int, body: dict):
        self.status = status
        self.body = body


def _query(request):
    """(store, first day, last day, params) or ReportError."""
    serializer = ReportQuerySerializer(data=request.query_params)
    if not serializer.is_valid():
        raise ReportError(400, serializer.errors)
    params = serializer.validated_data
    store = Store.objects.for_tenant(current_tenant(request)).filter(id=params["store_id"]).first()
    if store is None:
        raise ReportError(404, {"detail": "Store not found."})
    today = timezone.localtime(timezone=ZoneInfo(store.timezone)).date()
    end = params.get("created_to") or today
    start = params.get("created_from") or end - timedelta(days=DEFAULT_DAYS - 1)
    if start > end:
        raise ReportError(400, {"created_from": "The first day must not be after the last."})
    if (end - start).days + 1 > MAX_DAYS:
        raise ReportError(400, {"created_to": f"Choose at most {MAX_DAYS} days."})
    return store, start, end, params


def _range(store, start, end) -> dict:
    return {
        "store_id": store.id,
        "currency": store.default_currency,
        "created_from": start,
        "created_to": end,
    }


@extend_schema(
    parameters=[*RANGE, GROUP],
    responses={200: PeriodReportSerializer, **errors(400, 403, 404)},
    summary="Sales per day, week or month",
)
@api_view(["GET"])
@permission_classes(PERMISSIONS)
def periods(request):
    try:
        store, start, end, params = _query(request)
    except ReportError as error:
        return Response(error.body, status=error.status)
    report = periods_report(store, start, end, params["group"])
    return Response(
        PeriodReportSerializer(
            {**_range(store, start, end), "group": params["group"], **report}
        ).data
    )


@extend_schema(
    parameters=RANGE,
    responses={200: ProductReportSerializer, **errors(400, 403, 404)},
    summary="Sales per product variant (item prices before order discounts)",
)
@api_view(["GET"])
@permission_classes(PERMISSIONS)
def products(request):
    try:
        store, start, end, _ = _query(request)
    except ReportError as error:
        return Response(error.body, status=error.status)
    report = products_report(store, start, end)
    return Response(ProductReportSerializer({**_range(store, start, end), **report}).data)


@extend_schema(
    parameters=RANGE,
    responses={200: PaymentReportSerializer, **errors(400, 403, 404)},
    summary="Sales per payment provider",
)
@api_view(["GET"])
@permission_classes(PERMISSIONS)
def payments(request):
    try:
        store, start, end, _ = _query(request)
    except ReportError as error:
        return Response(error.body, status=error.status)
    report = payments_report(store, start, end)
    return Response(PaymentReportSerializer({**_range(store, start, end), **report}).data)


TOTAL_COLUMNS = ["orders", "net", "vat", "gross", "refunds", "after_refunds"]
CSV_COLUMNS = {
    "periods": ["period", *TOTAL_COLUMNS],
    "products": ["sku", "product_name", "quantity", "net", "vat", "gross"],
    "payments": ["provider", "name", *TOTAL_COLUMNS],
}


@extend_schema(
    parameters=[
        OpenApiParameter("report", str, enum=list(REPORTS), required=True),
        *RANGE,
        GROUP,
        DELIMITER,
    ],
    responses={200: CSV, **errors(400, 403, 404)},
    summary="Export a sales report as CSV (one row per period, product or provider)",
)
@api_view(["GET"])
@permission_classes(PERMISSIONS)
def export(request):
    try:
        store, start, end, params = _query(request)
        if "report" not in params:
            raise ReportError(400, {"report": f"Choose one of: {', '.join(REPORTS)}."})
    except ReportError as error:
        return Response(error.body, status=error.status)
    kind = params["report"]
    if kind == "periods":
        report = periods_report(store, start, end, params["group"])
    elif kind == "products":
        report = products_report(store, start, end)
    else:
        report = payments_report(store, start, end)
    columns = CSV_COLUMNS[kind]
    return csv_response(
        f"sales-{kind}-{store.slug}-{start:%Y%m%d}-{end:%Y%m%d}.csv",
        [*columns, "currency"],
        ([*(row[column] for column in columns), store.default_currency] for row in report["rows"]),
        delimiter_from(request.query_params.get("delimiter")),
    )
