"""Product reviews: who may write one, moderation and the public summary (plan U3.11)."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Avg, Count
from django.utils import timezone

from backend.apps.catalog import cache as catalog_cache
from backend.apps.events.services import record_event
from backend.apps.orders.models import Order
from backend.apps.reviews.models import Review

PURCHASED = (Order.Status.SHIPPED, Order.Status.COMPLETED)


class ReviewError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def purchase(buyer, product) -> Order | None:
    """The buyer's latest shipped or completed order of the product in its store."""
    return (
        Order.objects.filter(
            organization_id=product.organization_id,
            store_id=product.store_id,
            buyer_account=buyer,
            status__in=PURCHASED,
            items__variant__product=product,
        )
        .order_by("-created_at")
        .first()
    )


def author_name(buyer) -> str:
    """ "Ewa K." from the account's names; empty when the account has none."""
    first = buyer.first_name.strip()
    last = buyer.last_name.strip()
    return f"{first} {last[0]}." if first and last else first


def submit(buyer, product, *, rating: int, title: str, body: str) -> Review:
    """Create the buyer's review, or send a rejected one again. Raises ReviewError."""
    order = purchase(buyer, product)
    if order is None:
        raise ReviewError("Only buyers who received this product can review it.", 403)
    with transaction.atomic():
        review = Review.objects.select_for_update().filter(product=product, buyer=buyer).first()
        if review is not None and review.status != Review.Status.REJECTED:
            raise ReviewError("You have already reviewed this product.", 409)
        if review is None:
            review = Review(
                organization_id=product.organization_id,
                store_id=product.store_id,
                product=product,
                buyer=buyer,
            )
        review.order = order
        review.author_name = author_name(buyer)
        review.rating, review.title, review.body = rating, title, body
        review.status = Review.Status.PENDING
        review.rejection_reason = ""
        review.save()
        record_event(
            event_type="review.submitted",
            aggregate_type="review",
            aggregate_id=review.id,
            organization_id=review.organization_id,
            store_id=review.store_id,
            payload={"product_id": str(product.id), "rating": rating},
        )
    return review


def moderate(review: Review, *, approve: bool, reason: str = "", actor=None) -> Review:
    if not approve and not reason.strip():
        raise ReviewError("Give a reason for the rejection; the buyer sees it.")
    review.status = Review.Status.APPROVED if approve else Review.Status.REJECTED
    review.rejection_reason = "" if approve else reason.strip()
    review.moderated_by = actor
    review.moderated_at = timezone.now()
    review.save()
    catalog_cache.invalidate(review.organization_id)  # the product's rating changes
    return review


def set_reply(review: Review, text: str) -> Review:
    review.reply = text.strip()
    review.replied_at = timezone.now() if review.reply else None
    review.save()
    catalog_cache.invalidate(review.organization_id)
    return review


def _average(value) -> str | None:
    if value is None:
        return None
    return str(Decimal(value).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def summaries(product_ids: Iterable) -> dict[str, dict]:
    """{product id: {"average": "4.5" or None, "count": n}} from published reviews."""
    rows = (
        Review.objects.filter(product_id__in=list(product_ids), status=Review.Status.APPROVED)
        .values("product_id")
        .annotate(average=Avg("rating"), count=Count("id"))
    )
    found = {
        str(row["product_id"]): {"average": _average(row["average"]), "count": row["count"]}
        for row in rows
    }
    return {str(pid): found.get(str(pid), {"average": None, "count": 0}) for pid in product_ids}


def distribution(product) -> dict[str, int]:
    counts = dict(
        Review.objects.filter(product=product, status=Review.Status.APPROVED)
        .values_list("rating")
        .annotate(n=Count("id"))
    )
    return {str(stars): counts.get(stars, 0) for stars in range(5, 0, -1)}
