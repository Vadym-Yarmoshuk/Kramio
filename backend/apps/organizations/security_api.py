"""Organization sign-in policy (plan U2.14): require two-step verification."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.activity import capture
from backend.apps.activity.models import ActivityEntry
from backend.apps.identity.two_factor import used_second_factor
from backend.apps.openapi import errors
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions

ENABLE_WITHOUT_TWO_FACTOR = (
    "Sign in with two-step verification first, so that the new rule does not lock you out."
)


class OrganizationSecuritySerializer(serializers.Serializer):
    require_two_factor = serializers.BooleanField(
        help_text="Members must sign in with an authenticator app, a security key or a passkey."
    )
    session_two_factor = serializers.BooleanField(
        read_only=True, help_text="This session's sign-in used two-step verification."
    )


@extend_schema(
    methods=["GET"],
    responses={200: OrganizationSecuritySerializer, **errors(403)},
    summary="The organization's sign-in policy",
)
@extend_schema(
    methods=["PATCH"],
    request=OrganizationSecuritySerializer,
    responses={200: OrganizationSecuritySerializer, **errors(400, 403)},
    summary="Require (or stop requiring) two-step verification for members",
    description=(
        "Owners and admins only. Turning the rule on needs a session that used two-step "
        "verification. Organization API keys are not affected."
    ),
)
@api_view(["GET", "PATCH"])
@permission_classes(tenant_permissions(Capability.MANAGE_MEMBERS))
def organization_security(request):
    organization = current_tenant(request).organization
    if request.method == "PATCH":
        serializer = OrganizationSecuritySerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        wanted = serializer.validated_data.get("require_two_factor")
        if wanted is not None and wanted != organization.require_two_factor:
            if wanted and not used_second_factor(request):
                return Response({"require_two_factor": ENABLE_WITHOUT_TWO_FACTOR}, status=400)
            organization.require_two_factor = wanted
            organization.save(update_fields=["require_two_factor", "updated_at"])
            capture.record(
                request,
                organization_id=organization.id,
                action=ActivityEntry.Action.UPDATED,
                object_type="organizations.organization",
                object_id=organization.id,
                object_repr=organization.name,
                changes={"require_two_factor": [not wanted, wanted]},
            )
    return Response(
        {
            "require_two_factor": organization.require_two_factor,
            "session_two_factor": used_second_factor(request),
        }
    )
