"""Buyer accounts: saved addresses."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from backend.apps.buyers.models import BuyerAccount, BuyerAddress


class AddressError(Exception):
    """The address cannot be saved; the message is for the buyer."""


def _key(data: dict) -> tuple:
    return tuple(str(data.get(field, "")).strip().casefold() for field in BuyerAddress.FIELDS)


def save_address(
    buyer: BuyerAccount, organization_id, data: dict, *, make_default: bool = False
) -> BuyerAddress:
    """Save an address for the buyer in this organization. The same address is not saved
    twice (it is returned instead). The first address becomes the default."""
    with transaction.atomic():
        # One writer per buyer: the limit and the default flag stay consistent.
        BuyerAccount.objects.select_for_update().get(pk=buyer.pk)
        addresses = BuyerAddress.objects.filter(buyer=buyer, organization_id=organization_id)
        existing = next(
            (
                address
                for address in addresses
                if _key({field: getattr(address, field) for field in BuyerAddress.FIELDS})
                == _key(data)
            ),
            None,
        )
        if existing is None:
            if addresses.count() >= BuyerAddress.MAX_PER_ORGANIZATION:
                raise AddressError(
                    f"You can keep at most {BuyerAddress.MAX_PER_ORGANIZATION} addresses."
                )
            existing = BuyerAddress.objects.create(
                buyer=buyer,
                organization_id=organization_id,
                **{field: str(data.get(field, "")).strip() for field in BuyerAddress.FIELDS},
            )
        if make_default or not addresses.filter(is_default=True).exists():
            set_default(existing)
    return existing


def set_default(address: BuyerAddress) -> None:
    BuyerAddress.objects.filter(
        buyer=address.buyer_id, organization=address.organization_id
    ).exclude(pk=address.pk).update(is_default=False)
    if not address.is_default:
        address.is_default = True
        address.save(update_fields=("is_default", "updated_at"))


# --- The buyer's own data (GDPR, plan U2.13b) -------------------------------------------


def export_account(account: BuyerAccount, store) -> dict:
    """The account (shared by all Kramio stores) and what this store's owner keeps about
    the buyer: saved addresses and orders."""
    from backend.apps.buyers.api import account_orders

    return {
        "exported_at": timezone.now().isoformat(),
        "account": {
            "email": account.email,
            "email_verified": account.email_verified,
            "first_name": account.first_name,
            "last_name": account.last_name,
            "created_at": account.created_at.isoformat(),
            "last_login_at": account.last_login_at.isoformat() if account.last_login_at else None,
        },
        "store": {"name": store.name},
        "saved_addresses": [
            {field: getattr(address, field) for field in BuyerAddress.FIELDS}
            for address in BuyerAddress.objects.filter(
                buyer=account, organization_id=store.organization_id
            )
        ],
        "orders": [
            {
                "number": order.number,
                "created_at": order.created_at.isoformat(),
                "status": order.status,
                "payment_status": order.payment_status,
                "currency": order.currency,
                "total": f"{order.grand_total:.2f}",
                "items": [
                    {"sku": item.sku, "name": item.product_name, "quantity": item.quantity}
                    for item in order.items.all()
                ],
                "shipping_address": order.shipping_address,
                "billing_address": order.billing_address,
                "customer_email": order.customer.email,
            }
            for order in account_orders(account, store)
        ],
        "reviews": [
            {
                "product": review.product.name,
                "rating": review.rating,
                "title": review.title,
                "body": review.body,
                "status": review.status,
                "created_at": review.created_at.isoformat(),
            }
            for review in account.reviews.filter(store=store).select_related("product")
        ],
    }


def delete_account(account: BuyerAccount) -> dict:
    """Delete the account and what only it holds: saved addresses in every store, the
    account's carts and its reviews. Orders stay with the stores' owners (their customer
    records), only the link to the account goes."""
    from backend.apps.carts.models import Cart
    from backend.apps.orders.models import Order

    with transaction.atomic():
        account = BuyerAccount.objects.select_for_update().get(pk=account.pk)
        result = {
            "saved_addresses": BuyerAddress.objects.filter(buyer=account).count(),
            "carts": Cart.objects.filter(buyer_account=account).count(),
            "orders_unlinked": Order.objects.filter(buyer_account=account).count(),
            "reviews": account.reviews.count(),
        }
        # Addresses, carts and reviews cascade; orders keep their data (SET_NULL).
        account.delete()
    return result
