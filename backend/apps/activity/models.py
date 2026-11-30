import uuid

from django.conf import settings
from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class ActivityEntry(models.Model):
    """One change of an organization's data made in the panel or with an API key.

    Written automatically (backend/apps/activity/capture.py) in the same transaction as
    the change, so a rolled-back change leaves no entry."""

    objects = TenantManager()

    class Action(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        DELETED = "deleted", "Deleted"
        # Written by backend/apps/privacy (GDPR), without the personal data itself.
        ANONYMIZED = "anonymized", "Personal data erased"
        EXPORTED = "exported", "Personal data exported"

    class ActorType(models.TextChoices):
        USER = "user", "User"
        API_KEY = "api_key", "API key"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="activity"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    # Kept when the user is deleted: an email, or "API key: <name>".
    actor_label = models.CharField(max_length=255)
    actor_type = models.CharField(max_length=20, choices=ActorType.choices)
    action = models.CharField(max_length=20, choices=Action.choices)
    # "<app label>.<model>", for example "catalog.product".
    object_type = models.CharField(max_length=100)
    object_id = models.CharField(max_length=64)
    object_repr = models.CharField(max_length=200)
    # {"field": [old, new]}; secrets are masked.
    changes = models.JSONField(default=dict)
    request_id = models.CharField(max_length=64, blank=True)
    method = models.CharField(max_length=10)
    path = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=("organization", "-created_at")),
            models.Index(fields=("organization", "object_type", "object_id")),
            models.Index(fields=("created_at",)),
        ]

    def __str__(self) -> str:
        return f"{self.actor_label} {self.action} {self.object_type} {self.object_id}"
