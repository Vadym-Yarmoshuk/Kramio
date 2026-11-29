from rest_framework import serializers

from backend.apps.orders.serializers import PickupPointSerializer
from backend.apps.shipping.models import Shipment, ShipmentEvent
from backend.apps.shipping.services import MANUAL_STATUSES


class ShipmentSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    carrier = serializers.CharField()
    carrier_name = serializers.CharField()
    service = serializers.CharField()
    service_name = serializers.CharField()
    status = serializers.ChoiceField(choices=Shipment.Status.choices)
    tracking_number = serializers.CharField(allow_blank=True)
    tracking_url = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()


class ShipmentEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShipmentEvent
        fields = ("status", "description", "occurred_at")


class ShipmentSerializer(ShipmentSummarySerializer):
    """A shipment in the panel: the summary plus what the merchant works with."""

    parcel = serializers.CharField(allow_blank=True)
    pickup_point = PickupPointSerializer(allow_null=True)
    failure_reason = serializers.CharField(allow_blank=True)
    has_label = serializers.BooleanField()
    manual_status = serializers.BooleanField(
        help_text="The merchant sets delivered, returned or cancelled by hand."
    )
    events = ShipmentEventSerializer(many=True)


class ShipmentCreateSerializer(serializers.Serializer):
    parcel = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    tracking_number = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    tracking_url = serializers.URLField(
        max_length=500, required=False, allow_blank=True, default=""
    )


# Statuses the merchant may set by hand (named in ENUM_NAME_OVERRIDES).
MANUAL_STATUS_CHOICES = [
    (status, label) for status, label in Shipment.Status.choices if status in MANUAL_STATUSES
]


class ShipmentStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=MANUAL_STATUS_CHOICES)


class CarrierServiceSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    pickup_point = serializers.BooleanField()
    parcels = serializers.ListField(
        child=serializers.ListField(child=serializers.CharField(), min_length=2, max_length=2),
        help_text="(code, name) pairs of parcel sizes.",
    )


class CarrierSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    manual_status = serializers.BooleanField()
    services = CarrierServiceSerializer(many=True)


class ShipmentOptionsSerializer(serializers.Serializer):
    """How the order's shipments are created: its carrier and service."""

    carrier = CarrierSerializer(allow_null=True)
    service = CarrierServiceSerializer(allow_null=True)
    available = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True, help_text="Why shipments cannot be created.")
