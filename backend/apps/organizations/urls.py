from django.urls import path

from backend.apps.organizations.api import (
    accept_invitation,
    organization_invitations,
    organization_members,
    organizations,
    update_organization_member,
)
from backend.apps.organizations.security_api import organization_security

urlpatterns = [
    path("", organizations, name="organization-list-create"),
    path("invitations/accept/", accept_invitation, name="invitation-accept"),
    path("security/", organization_security, name="organization-security"),
    path(
        "<uuid:organization_id>/members/",
        organization_members,
        name="organization-members",
    ),
    path(
        "<uuid:organization_id>/members/<uuid:membership_id>/",
        update_organization_member,
        name="organization-member-update",
    ),
    path(
        "<uuid:organization_id>/invitations/",
        organization_invitations,
        name="organization-invitations",
    ),
]
