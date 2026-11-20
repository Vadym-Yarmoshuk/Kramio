"""Shared OpenAPI (drf-spectacular) building blocks for the function-based API views.

Every API view declares its request and response shapes with `@extend_schema`, so the
schema at /api/schema/ is complete and the frontend types can be generated from it.
CI runs `manage.py spectacular --validate --fail-on-warn`.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import OpenApiResponse, inline_serializer
from rest_framework import serializers


class ErrorSerializer(serializers.Serializer):
    """Error body for 4xx responses without field errors."""

    detail = serializers.CharField()


class LimitErrorSerializer(ErrorSerializer):
    code = serializers.CharField()
    resource = serializers.CharField(required=False)
    limit = serializers.IntegerField(required=False, allow_null=True)


ERROR_DESCRIPTIONS = {
    400: "Invalid input, or no organization selected (`detail`), or field errors",
    401: "Not signed in",
    403: "Not allowed for this organization role, or a plan limit was reached",
    404: "Not found in the selected organization",
    409: "Conflict with the current state (duplicate, sold out, rule violation)",
    410: "No longer valid",
    429: "Too many requests; see Retry-After",
    503: "A dependency (object storage) is unavailable",
}


def errors(*codes: int) -> dict[int, OpenApiResponse]:
    """`responses={**errors(400, 404)}` for documented error status codes."""
    return {
        code: OpenApiResponse(response=ErrorSerializer, description=ERROR_DESCRIPTIONS[code])
        for code in codes
    }


def paginated(name: str, item: Any) -> Any:
    """Page of `item` in the DRF PageNumberPagination format."""
    return inline_serializer(
        name=name,
        fields={
            "count": serializers.IntegerField(),
            "next": serializers.URLField(allow_null=True),
            "previous": serializers.URLField(allow_null=True),
            "results": item(many=True),
        },
    )
