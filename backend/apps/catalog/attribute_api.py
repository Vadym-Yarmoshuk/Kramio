"""A store's product attributes and their allowed values (panel)."""

from django.db import IntegrityError, transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.catalog.attributes import AttributeError_, save_values, usage
from backend.apps.catalog.models import Attribute
from backend.apps.openapi import errors
from backend.apps.stores.api import tenant_store_or_none
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.permissions import tenant_permissions

PERMISSIONS = tenant_permissions(Capability.MANAGE_CATALOG)


class AttributeValueSerializer(serializers.Serializer):
    id = serializers.UUIDField(required=False, allow_null=True)
    value = serializers.CharField(max_length=100)


class AttributeSerializer(serializers.ModelSerializer):
    code = serializers.SlugField(
        max_length=50, required=False, help_text="Fixed after creation; the key in `attributes`."
    )
    values = AttributeValueSerializer(many=True, required=False)

    class Meta:
        model = Attribute
        fields = ("id", "code", "name", "level", "filterable", "position", "values")
        read_only_fields = ("id",)

    def validate(self, attrs):
        if self.instance is not None:
            if "code" in attrs and attrs["code"] != self.instance.code:
                raise serializers.ValidationError({"code": "The code cannot change."})
            if "level" in attrs and attrs["level"] != self.instance.level:
                raise serializers.ValidationError({"level": "The level cannot change."})
        elif not attrs.get("code"):
            raise serializers.ValidationError({"code": "Enter a code, for example size."})
        return attrs


def _data(attribute: Attribute) -> dict:
    return {
        "id": str(attribute.id),
        "code": attribute.code,
        "name": attribute.name,
        "level": attribute.level,
        "filterable": attribute.filterable,
        "position": attribute.position,
        "values": [{"id": str(item.id), "value": item.value} for item in attribute.values.all()],
    }


def _save(store, serializer, instance=None):
    data = dict(serializer.validated_data)
    values = data.pop("values", None)
    try:
        with transaction.atomic():
            if instance is None:
                # A new attribute goes to the end, unless a position is given.
                data.setdefault("position", Attribute.objects.filter(store=store).count())
                instance = Attribute.objects.create(
                    organization_id=store.organization_id, store=store, **data
                )
            else:
                for field, value in data.items():
                    setattr(instance, field, value)
                instance.save()
            if values is not None:
                save_values(
                    instance, [{"id": item.get("id"), "value": item["value"]} for item in values]
                )
    except IntegrityError:
        return None, Response(
            {"code": "This code is already used in this store."}, status=status.HTTP_409_CONFLICT
        )
    except AttributeError_ as exc:
        return None, Response({"values": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
    return Attribute.objects.prefetch_related("values").get(pk=instance.pk), None


@extend_schema(
    methods=["GET"],
    responses={200: AttributeSerializer(many=True), **errors(404)},
    summary="The store's product attributes",
)
@extend_schema(
    methods=["POST"],
    request=AttributeSerializer,
    responses={201: AttributeSerializer, **errors(400, 403, 404, 409)},
    summary="Add a product attribute",
)
@api_view(["GET", "POST"])
@permission_classes(PERMISSIONS)
def store_attributes(request, store_id):
    store = tenant_store_or_none(request, store_id)
    if store is None:
        return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "GET":
        attributes = Attribute.objects.filter(store=store).prefetch_related("values")
        return Response([_data(attribute) for attribute in attributes])
    serializer = AttributeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    attribute, error = _save(store, serializer)
    return error or Response(_data(attribute), status=status.HTTP_201_CREATED)


@extend_schema(
    methods=["PATCH"],
    request=AttributeSerializer,
    responses={200: AttributeSerializer, **errors(400, 403, 404, 409)},
    summary="Change an attribute and its values (a renamed value is renamed everywhere)",
)
@extend_schema(
    methods=["DELETE"],
    responses={204: None, **errors(403, 404, 409)},
    summary="Delete an attribute that no product or variant uses",
)
@api_view(["PATCH", "DELETE"])
@permission_classes(PERMISSIONS)
def store_attribute_detail(request, store_id, attribute_id):
    store = tenant_store_or_none(request, store_id)
    attribute = (
        Attribute.objects.filter(store=store, pk=attribute_id).prefetch_related("values").first()
        if store
        else None
    )
    if attribute is None:
        return Response({"detail": "Attribute not found."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "DELETE":
        used = sum(usage(attribute, item.value) for item in attribute.values.all())
        if used:
            return Response(
                {"detail": f"{attribute.name} is used by {used} products or variants."},
                status=status.HTTP_409_CONFLICT,
            )
        attribute.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    serializer = AttributeSerializer(attribute, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    attribute, error = _save(store, serializer, attribute)
    return error or Response(_data(attribute))
