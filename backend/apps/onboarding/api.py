"""The getting-started checklist on the panel overview (plan U3.17)."""

from uuid import UUID

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.activity import capture
from backend.apps.activity.models import ActivityEntry
from backend.apps.onboarding.services import STEPS, checklist
from backend.apps.openapi import errors
from backend.apps.stores.models import Store
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions


class OnboardingStepSerializer(serializers.Serializer):
    key = serializers.ChoiceField(choices=STEPS)
    done = serializers.BooleanField()


class OnboardingChecklistSerializer(serializers.Serializer):
    dismissed = serializers.BooleanField(help_text="An owner or admin hid the checklist.")
    completed = serializers.IntegerField()
    total = serializers.IntegerField()
    steps = OnboardingStepSerializer(many=True)


class OnboardingDismissSerializer(serializers.Serializer):
    dismissed = serializers.BooleanField(help_text="true hides the checklist; false shows it.")


@extend_schema(
    parameters=[OpenApiParameter("store_id", str, required=True)],
    responses={200: OnboardingChecklistSerializer, **errors(400, 404)},
    summary="The getting-started checklist of a store",
)
@api_view(["GET"])
@permission_classes(tenant_permissions())
def onboarding_checklist(request):
    tenant = current_tenant(request)
    try:
        store_id = UUID(request.query_params.get("store_id", ""))
    except ValueError:
        return Response({"detail": "Provide a valid store_id."}, status=400)
    store = Store.objects.for_tenant(tenant).filter(id=store_id).first()
    if store is None:
        return Response({"detail": "Store not found."}, status=404)
    steps = checklist(store)
    return Response(
        OnboardingChecklistSerializer(
            {
                "dismissed": tenant.organization.onboarding_dismissed_at is not None,
                "completed": sum(steps.values()),
                "total": len(steps),
                "steps": [{"key": key, "done": done} for key, done in steps.items()],
            }
        ).data
    )


@extend_schema(
    request=OnboardingDismissSerializer,
    responses={200: OnboardingDismissSerializer, **errors(400, 403)},
    summary="Hide or show the getting-started checklist (owners and admins)",
)
@api_view(["POST"])
@permission_classes(tenant_permissions(Capability.MANAGE_MEMBERS))
def dismiss(request):
    serializer = OnboardingDismissSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    value = serializer.validated_data["dismissed"]
    organization = current_tenant(request).organization
    before = organization.onboarding_dismissed_at is not None
    if value != before:
        organization.onboarding_dismissed_at = timezone.now() if value else None
        organization.save(update_fields=["onboarding_dismissed_at", "updated_at"])
        capture.record(
            request,
            organization_id=organization.id,
            action=ActivityEntry.Action.UPDATED,
            object_type="organizations.organization",
            object_id=organization.id,
            object_repr=organization.name,
            changes={"onboarding_dismissed": [before, value]},
        )
    return Response({"dismissed": value})
