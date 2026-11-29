"""Buyer accounts: saved addresses."""

from __future__ import annotations

from django.db import transaction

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
