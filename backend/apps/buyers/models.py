import uuid

from django.db import models


class BuyerAccount(models.Model):
    """A storefront buyer, signed in through the buyer realm in Keycloak.

    Not a Django user: buyers never reach the merchant panel. One account works in every
    store of the platform; each store sees only its own orders (orders keep the link).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # The `sub` claim of the buyer realm: stable even when the email changes.
    subject = models.CharField(max_length=255, unique=True)
    email = models.EmailField()
    email_verified = models.BooleanField(default=False)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_login_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=("email",))]

    def __str__(self) -> str:
        return self.email
