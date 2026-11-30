"""GDPR: export and erase a customer's personal data in one organization (plan U2.13).

Erasure anonymizes: the customer's name, email and phone get placeholders, saved
addresses are deleted, and address snapshots on orders keep only the country. Orders
stay (amounts and items, for sales figures), and invoices and correction invoices stay
unchanged because tax law requires keeping them (verify the period with a specialist).
The activity log and webhook payloads that copied the data are cleaned as well.
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from backend.apps.activity import capture
from backend.apps.activity.models import ActivityEntry
from backend.apps.orders.models import Customer, CustomerAddress, Order

# Orders that still need the buyer's address or contact.
OPEN_STATUSES = (
    Order.Status.DRAFT,
    Order.Status.CONFIRMED,
    Order.Status.PROCESSING,
    Order.Status.SHIPPED,
)
PLACEHOLDER_NAME = "Anonymized"


class PrivacyError(Exception):
    """The data cannot be erased now; the message is for the merchant."""


def _money(value) -> str:
    return f"{value:.2f}"


def export_customer(customer: Customer) -> dict:
    """Everything the organization keeps about the customer, as plain JSON."""
    from backend.apps.buyers.models import BuyerAddress
    from backend.apps.digital.models import DigitalDelivery
    from backend.apps.shipping.models import Shipment

    orders = list(
        Order.objects.filter(customer=customer)
        .select_related("store")
        .prefetch_related("items")
        .order_by("created_at")
    )
    order_ids = [order.id for order in orders]
    buyer_ids = {order.buyer_account_id for order in orders if order.buyer_account_id}
    invoices = []
    for order in orders:
        invoice = getattr(order, "invoice", None)
        if invoice is not None:
            invoices.append(
                {
                    "number": invoice.number,
                    "order": order.number,
                    "issue_date": invoice.issue_date.isoformat(),
                    "buyer": invoice.buyer,
                    "total_gross": _money(invoice.total_gross),
                    "currency": invoice.currency,
                }
            )
    deliveries = DigitalDelivery.objects.filter(order_id__in=order_ids).prefetch_related(
        "downloads"
    )
    return {
        "exported_at": timezone.now().isoformat(),
        "customer": {
            "email": customer.email,
            "first_name": customer.first_name,
            "last_name": customer.last_name,
            "phone": customer.phone,
            "created_at": customer.created_at.isoformat(),
        },
        "addresses": [
            {field: getattr(address, field) for field in _ADDRESS_FIELDS}
            | {"type": address.address_type}
            for address in CustomerAddress.objects.filter(customer=customer)
        ],
        "orders": [
            {
                "number": order.number,
                "store": order.store.name,
                "created_at": order.created_at.isoformat(),
                "status": order.status,
                "payment_status": order.payment_status,
                "currency": order.currency,
                "items": [
                    {
                        "sku": item.sku,
                        "name": item.product_name,
                        "quantity": item.quantity,
                        "unit_price": _money(item.unit_price),
                    }
                    for item in order.items.all()
                ],
                "shipping_total": _money(order.shipping_total),
                "discount_total": _money(order.discount_total),
                "shipping_address": order.shipping_address,
                "billing_address": order.billing_address,
                "buyer_tax_id": order.buyer_tax_id,
                "shipping_method": order.shipping_method_name or order.shipping_method,
                "pickup_point": order.pickup_point,
                "terms_version": order.terms_version,
                "terms_accepted_at": (
                    order.terms_accepted_at.isoformat() if order.terms_accepted_at else None
                ),
            }
            for order in orders
        ],
        "invoices": invoices,
        "shipments": [
            {
                "order": shipment.order.number,
                "carrier": shipment.carrier,
                "status": shipment.status,
                "tracking_number": shipment.tracking_number,
            }
            for shipment in Shipment.objects.filter(order_id__in=order_ids).select_related("order")
        ],
        "digital_downloads": [
            {
                "order": str(delivery.order_id),
                "downloads": [
                    {
                        "at": download.created_at.isoformat(),
                        "ip_network": download.ip_network,
                        "user_agent": download.user_agent,
                    }
                    for download in delivery.downloads.all()
                ],
            }
            for delivery in deliveries
        ],
        "saved_checkout_addresses": [
            {field: getattr(address, field) for field in BuyerAddress.FIELDS}
            for address in BuyerAddress.objects.filter(
                organization_id=customer.organization_id, buyer_id__in=buyer_ids
            )
        ],
    }


_ADDRESS_FIELDS = (
    "first_name",
    "last_name",
    "company",
    "line1",
    "line2",
    "city",
    "region",
    "postal_code",
    "country_code",
    "phone",
)


def open_orders(customer: Customer) -> int:
    return Order.objects.filter(customer=customer, status__in=OPEN_STATUSES).count()


def _country_only(address: dict | None) -> dict:
    country = (address or {}).get("country_code")
    return {"country_code": country} if country else {}


def anonymize_customer(customer: Customer, *, request=None) -> dict:
    """Erase the customer's personal data in its organization. Returns what changed."""
    from backend.apps.buyers.models import BuyerAddress
    from backend.apps.digital.models import DownloadRecord
    from backend.apps.integrations.models import WebhookDelivery

    with transaction.atomic(), capture.paused():
        customer = Customer.objects.select_for_update().get(pk=customer.pk)
        if customer.anonymized_at is not None:
            raise PrivacyError("This customer's data is already erased.")
        if open_orders(customer):
            raise PrivacyError(
                "The customer has open orders. Complete or cancel them first: they still "
                "need the address."
            )
        orders = list(Order.objects.select_for_update().filter(customer=customer))
        order_ids = [order.id for order in orders]
        buyer_ids = {order.buyer_account_id for order in orders if order.buyer_account_id}
        for order in orders:
            order.shipping_address = _country_only(order.shipping_address)
            order.billing_address = _country_only(order.billing_address)
            order.buyer_tax_id = ""
            order.buyer_account = None
            order.save(
                update_fields=(
                    "shipping_address",
                    "billing_address",
                    "buyer_tax_id",
                    "buyer_account",
                    "updated_at",
                )
            )
        address_ids = [
            str(pk)
            for pk in CustomerAddress.objects.filter(customer=customer).values_list("pk", flat=True)
        ]
        addresses, _ = CustomerAddress.objects.filter(customer=customer).delete()
        saved, _ = BuyerAddress.objects.filter(
            organization_id=customer.organization_id, buyer_id__in=buyer_ids
        ).delete()
        downloads = DownloadRecord.objects.filter(delivery__order_id__in=order_ids).update(
            ip_network="", user_agent=""
        )
        webhooks = 0
        for delivery in WebhookDelivery.objects.filter(
            organization_id=customer.organization_id,
            payload__data__object__id__in=[str(order_id) for order_id in order_ids],
        ):
            obj = delivery.payload["data"]["object"]
            obj["customer"] = {}
            delivery.save(update_fields=("payload",))
            webhooks += 1
        log = ActivityEntry.objects.filter(organization_id=customer.organization_id).filter(
            Q(object_type="orders.customer", object_id=str(customer.id))
            | Q(object_type="orders.order", object_id__in=[str(i) for i in order_ids])
            | Q(object_type="orders.customeraddress", object_id__in=address_ids)
        )
        log_entries = log.update(changes={}, object_repr=PLACEHOLDER_NAME)

        customer.email = f"anonymized-{customer.id.hex}@anonymized.invalid"
        customer.first_name = PLACEHOLDER_NAME
        customer.last_name = ""
        customer.phone = ""
        customer.anonymized_at = timezone.now()
        customer.save()
        result = {
            "orders": len(order_ids),
            "addresses": addresses,
            "saved_checkout_addresses": saved,
            "download_records": downloads,
            "webhook_deliveries": webhooks,
            "activity_entries": log_entries,
        }
        capture.record(
            request,
            organization_id=customer.organization_id,
            action=ActivityEntry.Action.ANONYMIZED,
            object_type="orders.customer",
            object_id=customer.id,
            object_repr=PLACEHOLDER_NAME,
            changes={key: [None, value] for key, value in result.items()},
        )
    return result


def anonymize_inactive_customers(now=None) -> int:
    """The nightly job: customers whose last activity is older than their organization's
    setting. Customers with open orders are skipped."""
    from backend.apps.privacy.models import PrivacySettings

    now = now or timezone.now()
    erased = 0
    for row in PrivacySettings.objects.filter(anonymize_customers_after_months__isnull=False):
        months = row.anonymize_customers_after_months or 0
        cutoff = now - timedelta(days=30 * months)
        candidates = (
            Customer.objects.filter(organization_id=row.organization_id, anonymized_at=None)
            .annotate(last_order=Max("orders__created_at"))
            .filter(Q(last_order__lt=cutoff) | Q(last_order=None, created_at__lt=cutoff))
            .exclude(orders__status__in=OPEN_STATUSES)
        )
        for customer in candidates[: settings.PRIVACY_BATCH_SIZE]:
            try:
                anonymize_customer(customer)
            except PrivacyError:
                continue
            erased += 1
    return erased


def clear_download_details(now=None) -> int:
    """IP networks and browsers of digital downloads are kept only for a short time."""
    from backend.apps.digital.models import DownloadRecord

    cutoff = (now or timezone.now()) - timedelta(days=settings.DOWNLOAD_DETAILS_RETENTION_DAYS)
    return (
        DownloadRecord.objects.filter(created_at__lt=cutoff)
        .exclude(ip_network="", user_agent="")
        .update(ip_network="", user_agent="")
    )
