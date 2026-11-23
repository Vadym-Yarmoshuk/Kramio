"""Housekeeping for guest carts."""

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from backend.apps.carts.models import Cart


def purge_carts(now=None) -> int:
    """Delete carts nobody can use any more. Returns the number of deleted carts.

    - active carts past their expiry date;
    - empty carts older than a day (every storefront visit without a cookie makes one);
    - converted carts older than 30 days (orders keep their own copy of the lines).
    """
    now = now or timezone.now()
    stale = Cart.objects.filter(
        Q(status=Cart.Status.ACTIVE, expires_at__lt=now)
        | Q(status=Cart.Status.EXPIRED)
        | Q(status=Cart.Status.ACTIVE, items__isnull=True, created_at__lt=now - timedelta(days=1))
        | Q(status=Cart.Status.CONVERTED, updated_at__lt=now - timedelta(days=30))
    )
    deleted, _ = Cart.objects.filter(pk__in=stale.values("pk")).delete()
    return deleted
