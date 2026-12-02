import uuid

from django.conf import settings
from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class Review(models.Model):
    """A buyer's review of a product they bought in the store (plan U3.11).

    Only buyers signed in with an account and with a shipped or completed order of the
    product can write one: every review is a verified purchase. A new or changed review
    waits for the merchant's approval before the storefront shows it.
    """

    objects = TenantManager()

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for approval"
        APPROVED = "approved", "Published"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    store = models.ForeignKey("stores.Store", on_delete=models.CASCADE, related_name="reviews")
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, related_name="reviews")
    # Deleting the buyer account deletes its reviews (their text is the buyer's data).
    buyer = models.ForeignKey(
        "buyers.BuyerAccount", on_delete=models.CASCADE, related_name="reviews"
    )
    # The purchase that made the review possible.
    order = models.ForeignKey(
        "orders.Order", on_delete=models.SET_NULL, null=True, blank=True, related_name="reviews"
    )
    # Shown on the storefront: first name and the initial of the last name, or empty.
    author_name = models.CharField(max_length=160, blank=True)
    rating = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=120)
    body = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    rejection_reason = models.CharField(max_length=255, blank=True)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    moderated_at = models.DateTimeField(null=True, blank=True)
    # The store's public answer.
    reply = models.TextField(blank=True)
    replied_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("product", "buyer"), name="review_once_per_buyer"),
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="review_rating_1_to_5"
            ),
        ]
        indexes = [
            models.Index(fields=("product", "status")),
            models.Index(fields=("organization", "status", "created_at")),
        ]

    def __str__(self) -> str:
        return f"{self.rating}/5 {self.title}"
