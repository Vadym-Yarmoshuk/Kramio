from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.accounts.permissions import is_platform_operator
from backend.apps.identity.two_factor import used_second_factor
from backend.apps.openapi import errors
from backend.apps.organizations.models import Membership, Organization
from backend.apps.tenancy import context as tenancy


class SelectOrganizationSerializer(serializers.Serializer):
    organization_id = serializers.UUIDField()


class CurrentUserSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    display_name = serializers.CharField()
    is_superuser = serializers.BooleanField()
    is_platform_operator = serializers.BooleanField()
    groups = serializers.ListField(child=serializers.CharField())
    two_factor = serializers.BooleanField(
        help_text="This session's sign-in used two-step verification (plan U2.14)."
    )


class OrganizationChoiceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    slug = serializers.SlugField()
    role = serializers.ChoiceField(choices=Membership.Role.choices)
    requires_two_factor = serializers.BooleanField(
        help_text="Members must sign in with two-step verification to use it."
    )


class OrganizationsResponseSerializer(serializers.Serializer):
    organizations = OrganizationChoiceSerializer(many=True)
    selected_organization_id = serializers.UUIDField(allow_null=True)


def active_memberships_for(user):
    return Membership.objects.filter(
        user=user,
        status=Membership.Status.ACTIVE,
        organization__status=Organization.Status.ACTIVE,
    ).select_related("organization")


@extend_schema(responses=CurrentUserSerializer, summary="The signed-in user")
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def current_user(request):
    user = request.user
    return Response(
        {
            "id": str(user.pk),
            "email": user.email,
            "display_name": user.display_name,
            "is_superuser": user.is_superuser,
            "is_platform_operator": is_platform_operator(user),
            "groups": list(user.groups.values_list("name", flat=True)),
            "two_factor": used_second_factor(request),
        }
    )


@extend_schema(
    responses=OrganizationsResponseSerializer,
    summary="My organizations and the one selected for this session",
    description="Selects the first organization when the session has none.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def available_organizations(request):
    memberships = active_memberships_for(request.user).order_by("organization__name")
    organizations = [
        {
            "id": str(membership.organization_id),
            "name": membership.organization.name,
            "slug": membership.organization.slug,
            "role": membership.role,
            "requires_two_factor": membership.organization.require_two_factor,
        }
        for membership in memberships
    ]
    available_ids = {organization["id"] for organization in organizations}
    selected_id = request.session.get(tenancy.SESSION_KEY)
    if selected_id not in available_ids:
        tenancy.clear_organization(request)
        selected_id = None
        # A returning user (new session) continues in an organization they belong to,
        # instead of seeing the "create your organization" onboarding again.
        if organizations:
            selected_id = organizations[0]["id"]
            tenancy.select_organization(request, selected_id)
    return Response(
        {
            "organizations": organizations,
            "selected_organization_id": selected_id,
        }
    )


@extend_schema(
    request=SelectOrganizationSerializer,
    responses={200: OrganizationChoiceSerializer, **errors(400, 403)},
    summary="Select the organization for this session",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def select_organization(request):
    serializer = SelectOrganizationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    organization_id = serializer.validated_data["organization_id"]
    membership = (
        active_memberships_for(request.user).filter(organization_id=organization_id).first()
    )
    if membership is None:
        return Response(
            {"detail": "You do not have an active membership in this organization."},
            status=status.HTTP_403_FORBIDDEN,
        )

    tenancy.select_organization(request, membership.organization_id)
    return Response(
        {
            "id": str(membership.organization_id),
            "name": membership.organization.name,
            "slug": membership.organization.slug,
            "role": membership.role,
            "requires_two_factor": membership.organization.require_two_factor,
        }
    )


@ensure_csrf_cookie
def csrf_token(request):
    return JsonResponse({"csrfToken": get_token(request)})


class LogoutSerializer(serializers.Serializer):
    logout_url = serializers.URLField(
        help_text="Open this URL to end the Keycloak session too (OIDC RP-initiated logout)."
    )


def keycloak_logout_url(id_token: str | None) -> str:
    params = {
        "client_id": settings.OIDC_RP_CLIENT_ID,
        "post_logout_redirect_uri": f"{settings.APP_BASE_URL}/sign-in",
    }
    if id_token:
        params["id_token_hint"] = id_token
    return f"{settings.KEYCLOAK_ISSUER}/protocol/openid-connect/logout?{urlencode(params)}"


@extend_schema(
    request=None,
    responses={200: LogoutSerializer},
    summary="End the application session; the browser then opens logout_url",
    description=(
        "Ends the Django session and returns the Keycloak logout URL. Without the second "
        "step, Keycloak's single sign-on would sign the next person in on a shared device."
    ),
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    id_token = request.session.get("oidc_id_token")
    logout(request)
    return Response({"logout_url": keycloak_logout_url(id_token)})
