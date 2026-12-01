"""Saved filters of the panel lists (plan U3.14b).

Every member saves their own filters. Owners and admins can share a filter with the
team: every member then sees it, and only its author changes it (owners and admins can
also delete it).
"""

from django.db import IntegrityError, transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.openapi import errors
from backend.apps.orders.models import Order
from backend.apps.savedfilters.models import SavedFilter
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions

# The keys each list can save, with their allowed values (None: any text).
ALLOWED_KEYS: dict[str, dict[str, frozenset[str] | None]] = {
    SavedFilter.List.ORDERS: {
        "status": frozenset(Order.Status.values),
        "payment_status": frozenset(Order.PaymentStatus.values),
        "search": None,
    },
    SavedFilter.List.PRODUCTS: {"search": None},
    SavedFilter.List.CUSTOMERS: {"search": None},
}
MAX_VALUE_LENGTH = 200
NAME_TAKEN = "You already have a saved filter with this name for this list."


class SavedFilterSerializer(serializers.ModelSerializer):
    list = serializers.ChoiceField(source="list_name", choices=SavedFilter.List.choices)
    query = serializers.DictField(child=serializers.CharField(allow_blank=True))
    mine = serializers.SerializerMethodField()
    owner_name = serializers.SerializerMethodField()

    class Meta:
        model = SavedFilter
        fields = ("id", "list", "name", "query", "shared", "mine", "owner_name", "created_at")
        read_only_fields = ("id", "created_at")
        validators: list = []  # the view handles the unique name (409)

    def get_mine(self, item) -> bool:
        return item.owner_id == self.context["request"].user.pk

    def get_owner_name(self, item) -> str:
        return item.owner.display_name or item.owner.email

    def validate_name(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Give the filter a name.")
        return value

    def validate(self, attrs):
        list_name = attrs.get("list_name", getattr(self.instance, "list_name", None))
        if "query" in attrs:
            allowed = ALLOWED_KEYS[list_name]
            cleaned = {}
            for key, value in attrs["query"].items():
                value = value.strip()[:MAX_VALUE_LENGTH]
                if key not in allowed or not value:
                    continue  # pagination and unknown keys are not part of a filter
                choices = allowed[key]
                if choices is not None and value not in choices:
                    raise serializers.ValidationError({"query": f"{key}: choose a valid value."})
                cleaned[key] = value
            attrs["query"] = cleaned
        if attrs.get("shared") and not current_tenant(self.context["request"]).can(
            Capability.MANAGE_MEMBERS
        ):
            raise serializers.ValidationError(
                {"shared": "Only owners and admins can share a filter with the team."}
            )
        return attrs


def _visible(request):
    tenant = current_tenant(request)
    return (
        SavedFilter.objects.for_tenant(tenant)
        .select_related("owner")
        .filter(Q(owner=request.user) | Q(shared=True))
    )


@extend_schema(
    methods=["GET"],
    parameters=[OpenApiParameter("list", str, enum=SavedFilter.List.values)],
    responses={200: SavedFilterSerializer(many=True)},
    summary="My saved filters and the team's shared ones",
)
@extend_schema(
    methods=["POST"],
    request=SavedFilterSerializer,
    responses={201: SavedFilterSerializer, **errors(400, 409)},
    summary="Save the current filters of a list",
)
@api_view(["GET", "POST"])
@permission_classes(tenant_permissions())
def saved_filters(request):
    context = {"request": request}
    if request.method == "GET":
        queryset = _visible(request)
        list_name = request.query_params.get("list")
        if list_name:
            queryset = queryset.filter(list_name=list_name)
        return Response(SavedFilterSerializer(queryset, many=True, context=context).data)
    serializer = SavedFilterSerializer(data=request.data, context=context)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():  # a savepoint: the unique name may fail
            item = serializer.save(
                organization=current_tenant(request).organization, owner=request.user
            )
    except IntegrityError:
        return Response({"name": NAME_TAKEN}, status=status.HTTP_409_CONFLICT)
    return Response(
        SavedFilterSerializer(item, context=context).data, status=status.HTTP_201_CREATED
    )


@extend_schema(
    methods=["PATCH"],
    request=SavedFilterSerializer,
    responses={200: SavedFilterSerializer, **errors(400, 403, 404, 409)},
    summary="Rename, change or share a saved filter (its author only)",
)
@extend_schema(
    methods=["DELETE"],
    responses={204: None, **errors(403, 404)},
    summary="Delete a saved filter (its author; owners and admins for shared ones)",
)
@api_view(["PATCH", "DELETE"])
@permission_classes(tenant_permissions())
def saved_filter_detail(request, filter_id):
    item = _visible(request).filter(pk=filter_id).first()
    if item is None:
        return Response({"detail": "Saved filter not found."}, status=404)
    mine = item.owner_id == request.user.pk
    if request.method == "DELETE":
        if not mine and not current_tenant(request).can(Capability.MANAGE_MEMBERS):
            return Response({"detail": "Only the author can delete this filter."}, status=403)
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    if not mine:
        return Response({"detail": "Only the author can change this filter."}, status=403)
    serializer = SavedFilterSerializer(
        item, data=request.data, partial=True, context={"request": request}
    )
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            item = serializer.save()
    except IntegrityError:
        return Response({"name": NAME_TAKEN}, status=status.HTTP_409_CONFLICT)
    return Response(SavedFilterSerializer(item, context={"request": request}).data)
