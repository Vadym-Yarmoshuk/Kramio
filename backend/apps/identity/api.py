from django.contrib.auth import logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.organizations.models import Membership, Organization
from backend.apps.tenancy import context as tenancy


class SelectOrganizationSerializer(serializers.Serializer):
    organization_id = serializers.UUIDField()


def active_memberships_for(user):
    return Membership.objects.filter(
        user=user,
        status=Membership.Status.ACTIVE,
        organization__status=Organization.Status.ACTIVE,
    ).select_related("organization")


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
            "groups": list(user.groups.values_list("name", flat=True)),
        }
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
        }
    )


@ensure_csrf_cookie
def csrf_token(request):
    return JsonResponse({"csrfToken": get_token(request)})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)
