import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Organization(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        CLOSED = "closed", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=100, unique=True)
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PENDING,
    )
    # Plan U2.14: members must sign in with a second factor (OTP app, security key or
    # passkey) to use this organization. API keys are not affected.
    require_two_factor = models.BooleanField(default=False)
    # Plan U3.16: notify when a variant's available stock in a warehouse falls to this
    # number or below; 0 turns the notification off.
    low_stock_threshold = models.PositiveIntegerField(default=5)
    # Plan U3.17: an owner or admin hid the getting-started checklist.
    onboarding_dismissed_at = models.DateTimeField(null=True, blank=True)
    # Plan U3.6: a panel order that stays confirmed (not paid, not in progress) this many
    # days is cancelled and its reserved stock goes back; 0: never.
    panel_order_expiry_days = models.PositiveSmallIntegerField(default=14)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.name


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        MANAGER = "manager", "Manager"
        SALES = "sales", "Sales"
        WAREHOUSE = "warehouse", "Warehouse"
        ACCOUNTANT = "accountant", "Accountant"
        VIEWER = "viewer", "Viewer"

    class Status(models.TextChoices):
        INVITED = "invited", "Invited"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="organization_memberships",
    )
    role = models.CharField(max_length=30, choices=Role.choices)
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.INVITED,
    )
    joined_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "user"),
                name="membership_unique_org_user",
            ),
            models.UniqueConstraint(
                fields=("organization",),
                condition=Q(role="owner", status="active"),
                name="membership_one_active_owner_per_org",
            ),
        ]
        indexes = [
            models.Index(fields=("user", "status")),
            models.Index(fields=("organization", "status")),
        ]

    def __str__(self) -> str:
        return f"{self.user} — {self.organization} ({self.role})"


class Invitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="invitations",
    )
    email = models.EmailField()
    role = models.CharField(max_length=30, choices=Membership.Role.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_organization_invitations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "email"),
                condition=Q(accepted_at__isnull=True, revoked_at__isnull=True),
                name="invitation_unique_pending_org_email",
            ),
        ]
        indexes = [models.Index(fields=("organization", "expires_at"))]

    def __str__(self) -> str:
        return f"{self.email} → {self.organization} ({self.role})"
