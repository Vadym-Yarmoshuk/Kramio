import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.events.services import record_event
from backend.apps.openapi import errors
from backend.apps.organizations.handlers import INVITATION_CREATED, invitation_url
from backend.apps.organizations.models import Invitation, Membership, Organization
from backend.apps.organizations.serializers import (
    InvitationAcceptedSerializer,
    InvitationAcceptSerializer,
    InvitationCreatedSerializer,
    InvitationCreateSerializer,
    InvitationSerializer,
    MemberSerializer,
    MembershipUpdateSerializer,
    OrganizationCreateSerializer,
    OrganizationSerializer,
)
from backend.apps.security.ratelimit import rate_limit
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import (
    TenantContext,
    enforce_two_factor,
    select_organization,
    tenant_for_organization,
)
from backend.apps.tenancy.limits import Resource, enforce_limit


def member_manager(request, organization_id) -> TenantContext | None:
    """Tenant for the organization in the URL, if the user may manage its members."""
    tenant = tenant_for_organization(request.user, organization_id)
    if tenant is None or not tenant.can(Capability.MANAGE_MEMBERS):
        return None
    enforce_two_factor(request, tenant)
    return tenant


@extend_schema(
    methods=["GET"], responses=OrganizationSerializer(many=True), summary="List my organizations"
)
@extend_schema(
    methods=["POST"],
    request=OrganizationCreateSerializer,
    responses={201: OrganizationSerializer, **errors(400, 409)},
    summary="Create an organization (the caller becomes its owner)",
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def organizations(request):
    if request.method == "GET":
        queryset = Organization.objects.filter(
            memberships__user=request.user,
            memberships__status=Membership.Status.ACTIVE,
            status=Organization.Status.ACTIVE,
        ).order_by("name")
        return Response(OrganizationSerializer(queryset, many=True).data)

    serializer = OrganizationCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            organization = Organization.objects.create(
                name=serializer.validated_data["name"],
                slug=serializer.validated_data["slug"],
                status=Organization.Status.ACTIVE,
            )
            Membership.objects.create(
                organization=organization,
                user=request.user,
                role=Membership.Role.OWNER,
                status=Membership.Status.ACTIVE,
                joined_at=timezone.now(),
            )
    except IntegrityError:
        return Response(
            {"slug": "This organization slug is already in use."},
            status=status.HTTP_409_CONFLICT,
        )

    select_organization(request, organization.pk)
    return Response(
        OrganizationSerializer(organization).data,
        status=status.HTTP_201_CREATED,
    )


@rate_limit("sensitive")
@extend_schema(
    methods=["GET"],
    responses={200: InvitationSerializer(many=True), **errors(403)},
    summary="List pending invitations",
)
@extend_schema(
    methods=["POST"],
    request=InvitationCreateSerializer,
    responses={201: InvitationCreatedSerializer, **errors(400, 403, 409, 429)},
    summary="Invite a member by email",
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def organization_invitations(request, organization_id):
    membership = member_manager(request, organization_id)
    if membership is None:
        return Response(
            {"detail": "Only an organization owner or admin can manage invitations."},
            status=status.HTTP_403_FORBIDDEN,
        )

    invitations = Invitation.objects.filter(
        organization_id=organization_id,
        accepted_at__isnull=True,
        revoked_at__isnull=True,
    )
    if request.method == "GET":
        return Response(
            [
                {
                    "id": str(invitation.id),
                    "email": invitation.email,
                    "role": invitation.role,
                    "expires_at": invitation.expires_at,
                    "created_at": invitation.created_at,
                }
                for invitation in invitations.order_by("-created_at")
            ]
        )

    serializer = InvitationCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    email = serializer.validated_data["email"]
    if (
        serializer.validated_data["role"] == Membership.Role.ADMIN
        and membership.role != Membership.Role.OWNER
    ):
        return Response(
            {"role": "Only the organization owner can invite administrators."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if Membership.objects.filter(
        organization_id=organization_id,
        user__email__iexact=email,
        status=Membership.Status.ACTIVE,
    ).exists():
        return Response(
            {"email": "This user is already an active member of the organization."},
            status=status.HTTP_409_CONFLICT,
        )

    enforce_limit(membership.organization, Resource.MEMBERS)
    # Invitation emails carry the organization's name: cap them, so a new organization
    # cannot use the platform's mail domain to send bulk messages.
    sent_today = Invitation.objects.filter(
        organization_id=organization_id, created_at__gte=timezone.now() - timedelta(days=1)
    ).count()
    if sent_today >= settings.INVITATIONS_PER_DAY:
        return Response(
            {"detail": "Too many invitations today. Try again tomorrow."},
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = timezone.now()
    try:
        with transaction.atomic():
            invitations.filter(expires_at__lte=now).update(revoked_at=now)
            invitations.filter(email=email).update(revoked_at=now)
            invitation = Invitation.objects.create(
                organization_id=organization_id,
                email=email,
                role=serializer.validated_data["role"],
                token_hash=token_hash,
                expires_at=now + timedelta(days=7),
                created_by=request.user,
            )
            # The raw token travels only in sensitive_payload and is cleared after sending.
            record_event(
                event_type=INVITATION_CREATED,
                aggregate_type="invitation",
                aggregate_id=invitation.id,
                organization_id=invitation.organization_id,
                payload={"role": invitation.role},
                sensitive_payload={"token": token},
            )
    except IntegrityError:
        return Response(
            {"email": "An invitation for this email could not be created."},
            status=status.HTTP_409_CONFLICT,
        )

    return Response(
        {
            "id": str(invitation.id),
            "email": invitation.email,
            "role": invitation.role,
            "expires_at": invitation.expires_at,
            # Kept as a manual fallback; the link is also sent by email.
            "invitation_url": invitation_url(token),
            "email_queued": True,
        },
        status=status.HTTP_201_CREATED,
    )


@extend_schema(responses={200: MemberSerializer(many=True), **errors(403)}, summary="List members")
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def organization_members(request, organization_id):
    actor_membership = member_manager(request, organization_id)
    if actor_membership is None:
        return Response(
            {"detail": "Only an organization owner or admin can view its member list."},
            status=status.HTTP_403_FORBIDDEN,
        )

    members = (
        Membership.objects.filter(
            organization_id=organization_id,
            status__in=(Membership.Status.ACTIVE, Membership.Status.SUSPENDED),
            user__is_service_account=False,  # API keys are managed on their own page
        )
        .select_related("user")
        .order_by("user__email")
    )
    return Response(
        [
            {
                "id": str(member.id),
                "user_id": str(member.user_id),
                "email": member.user.email,
                "display_name": member.user.display_name,
                "role": member.role,
                "status": member.status,
                "joined_at": member.joined_at,
                "can_manage": (
                    member.role != Membership.Role.OWNER
                    and member.user_id != request.user.id
                    and (
                        actor_membership.role == Membership.Role.OWNER
                        or member.role != Membership.Role.ADMIN
                    )
                ),
            }
            for member in members
        ]
    )


@extend_schema(
    request=MembershipUpdateSerializer,
    responses={200: MemberSerializer, **errors(400, 403, 404, 409)},
    summary="Change a member's role or suspend/restore access",
)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_organization_member(request, organization_id, membership_id):
    actor_membership = member_manager(request, organization_id)
    if actor_membership is None:
        return Response(
            {"detail": "Only an organization owner or admin can manage members."},
            status=status.HTTP_403_FORBIDDEN,
        )

    member = (
        Membership.objects.filter(
            id=membership_id,
            organization_id=organization_id,
            # An API key's role changes only through a new key, never to Admin or Owner.
            user__is_service_account=False,
        )
        .select_related("user")
        .first()
    )
    if member is None:
        return Response({"detail": "Member not found."}, status=status.HTTP_404_NOT_FOUND)
    if member.role == Membership.Role.OWNER:
        return Response(
            {"detail": "The organization owner cannot be changed through member management."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if member.user_id == request.user.id:
        return Response(
            {"detail": "You cannot change your own organization membership."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if actor_membership.role != Membership.Role.OWNER and (
        member.role == Membership.Role.ADMIN or request.data.get("role") == Membership.Role.ADMIN
    ):
        return Response(
            {"detail": "Only the organization owner can manage administrator roles."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if member.status == Membership.Status.INVITED:
        return Response(
            {"detail": "Pending invitations must be managed through invitations."},
            status=status.HTTP_409_CONFLICT,
        )

    serializer = MembershipUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    # Suspended members do not count against plan limits; restoring one does.
    if (
        member.status != Membership.Status.ACTIVE
        and serializer.validated_data.get("status") == Membership.Status.ACTIVE
    ):
        enforce_limit(member.organization, Resource.MEMBERS)
    for field, value in serializer.validated_data.items():
        setattr(member, field, value)
    member.save(update_fields=(*serializer.validated_data.keys(), "updated_at"))
    return Response(
        {
            "id": str(member.id),
            "user_id": str(member.user_id),
            "email": member.user.email,
            "display_name": member.user.display_name,
            "role": member.role,
            "status": member.status,
            "joined_at": member.joined_at,
            "can_manage": True,
        }
    )


@rate_limit("sensitive")
@extend_schema(
    request=InvitationAcceptSerializer,
    responses={200: InvitationAcceptedSerializer, **errors(400, 403, 404, 409, 410, 429)},
    summary="Accept an invitation with its token",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def accept_invitation(request):
    serializer = InvitationAcceptSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    token_hash = hashlib.sha256(serializer.validated_data["token"].encode("utf-8")).hexdigest()
    now = timezone.now()

    try:
        with transaction.atomic():
            invitation = (
                Invitation.objects.select_for_update()
                .select_related("organization")
                .get(token_hash=token_hash)
            )
            if invitation.accepted_at or invitation.revoked_at:
                return Response(
                    {"detail": "This invitation is no longer valid."},
                    status=status.HTTP_410_GONE,
                )
            if invitation.expires_at <= now:
                return Response(
                    {"detail": "This invitation has expired."},
                    status=status.HTTP_410_GONE,
                )
            if invitation.organization.status != Organization.Status.ACTIVE:
                return Response(
                    {"detail": "This organization is not active."},
                    status=status.HTTP_410_GONE,
                )
            if (
                not request.user.is_active
                or not request.user.email_verified
                or request.user.email.strip().lower() != invitation.email
            ):
                return Response(
                    {
                        "detail": (
                            "Sign in with an account whose verified email matches the invitation."
                        )
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            membership = (
                Membership.objects.select_for_update()
                .filter(
                    organization=invitation.organization,
                    user=request.user,
                )
                .first()
            )
            if membership is None:
                membership = Membership.objects.create(
                    organization=invitation.organization,
                    user=request.user,
                    role=invitation.role,
                    status=Membership.Status.ACTIVE,
                    joined_at=now,
                )
            elif membership.status == Membership.Status.INVITED:
                membership.role = invitation.role
                membership.status = Membership.Status.ACTIVE
                membership.joined_at = now
                membership.save(update_fields=("role", "status", "joined_at", "updated_at"))
            elif membership.status == Membership.Status.SUSPENDED:
                return Response(
                    {"detail": "This membership is suspended. Contact an organization admin."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            invitation.accepted_at = now
            invitation.save(update_fields=("accepted_at",))

    except Invitation.DoesNotExist:
        return Response(
            {"detail": "This invitation is not valid."},
            status=status.HTTP_404_NOT_FOUND,
        )
    except IntegrityError:
        return Response(
            {"detail": "The invitation could not be accepted safely."},
            status=status.HTTP_409_CONFLICT,
        )

    select_organization(request, invitation.organization_id)
    return Response(
        {
            "organization_id": str(invitation.organization_id),
            "organization_name": invitation.organization.name,
            "role": membership.role,
        },
        status=status.HTTP_200_OK,
    )
