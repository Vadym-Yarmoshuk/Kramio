import uuid

from django.conf import settings
from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class InvoiceSettings(models.Model):
    """The seller on a store's invoices. Invoices copy these values when they are issued."""

    store = models.OneToOneField(
        "stores.Store", on_delete=models.CASCADE, related_name="invoice_settings"
    )
    seller_name = models.CharField(max_length=255, blank=True)
    # Street, postal code and city, one per line.
    seller_address = models.TextField(blank=True)
    seller_tax_id = models.CharField(max_length=32, blank=True)
    place_of_issue = models.CharField(max_length=100, blank=True)
    number_prefix = models.CharField(max_length=20, default="FV")
    # Optional text at the bottom of every invoice (for example a legal note).
    footer = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def complete(self) -> bool:
        return bool(
            self.seller_name.strip() and self.seller_address.strip() and self.seller_tax_id.strip()
        )


class InvoiceCounter(models.Model):
    """Last invoice number of a store in a year. Locked while a number is given out, in the
    same transaction as the invoice, so numbers have no gaps and no duplicates."""

    store = models.ForeignKey(
        "stores.Store", on_delete=models.CASCADE, related_name="invoice_counters"
    )
    year = models.PositiveSmallIntegerField()
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("store", "year"), name="invoice_counter_unique_year")
        ]


class Invoice(models.Model):
    """An issued invoice. Everything printed on it is a snapshot taken at issue time, so
    later changes to the order, the store or the products never change it."""

    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="invoices"
    )
    store = models.ForeignKey("stores.Store", on_delete=models.CASCADE, related_name="invoices")
    # RESTRICT: an invoiced order cannot be deleted on its own.
    order = models.OneToOneField("orders.Order", on_delete=models.RESTRICT, related_name="invoice")
    number = models.CharField(max_length=40)
    year = models.PositiveSmallIntegerField()
    sequence = models.PositiveIntegerField()
    issue_date = models.DateField()
    sale_date = models.DateField()
    place_of_issue = models.CharField(max_length=100, blank=True)
    locale = models.CharField(max_length=10)
    currency = models.CharField(max_length=3)
    seller = models.JSONField()
    buyer = models.JSONField()
    lines = models.JSONField()
    tax_breakdown = models.JSONField()
    total_net = models.DecimalField(max_digits=12, decimal_places=2)
    total_vat = models.DecimalField(max_digits=12, decimal_places=2)
    total_gross = models.DecimalField(max_digits=12, decimal_places=2)
    payment = models.JSONField(default=dict)
    footer = models.TextField(blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-year", "-sequence")
        constraints = [
            models.UniqueConstraint(
                fields=("store", "year", "sequence"), name="invoice_unique_sequence"
            ),
            models.UniqueConstraint(fields=("store", "number"), name="invoice_unique_number"),
        ]

    def __str__(self):
        return self.number
