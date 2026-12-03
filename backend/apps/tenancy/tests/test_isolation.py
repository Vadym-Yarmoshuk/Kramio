"""Tenant isolation across every merchant-panel endpoint.

The tests check invariants instead of one expected status per endpoint:

- a member of organization A can never read or change organization B's data,
  whatever IDs, query parameters or payloads it sends;
- no foreign key ever links objects of two organizations;
- a viewer can never write; without a selected organization every endpoint answers 400.

`test_every_panel_endpoint_is_covered` fails when a new panel URL is added without
being listed in ENDPOINTS, so new endpoints cannot skip these checks.
"""

import json
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.apps import apps
from django.db import models
from django.db.models import F
from django.test import TestCase
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.buyers.models import BuyerAccount
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import (
    Attribute,
    AttributeValue,
    Category,
    Price,
    Product,
    ProductCategory,
    ProductImage,
    ProductVariant,
)
from backend.apps.checkout.models import ShippingMethod
from backend.apps.digital.models import DigitalAsset, DigitalDelivery
from backend.apps.discounts.models import DiscountCode
from backend.apps.extensions.base import extension_configs
from backend.apps.integrations.keys import create_key
from backend.apps.integrations.models import WebhookDelivery, WebhookEndpoint
from backend.apps.invoices.models import Invoice, InvoiceCorrection
from backend.apps.notifications.models import Notification
from backend.apps.orders.models import Customer, CustomerAddress, Order, OrderItem
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments.models import Payment, Refund
from backend.apps.reviews.models import Review
from backend.apps.savedfilters.models import SavedFilter
from backend.apps.shipping.models import Shipment
from backend.apps.stores.models import Store
from backend.apps.tenancy.querysets import TenantQuerySet

UNSAFE = ("POST", "PUT", "PATCH", "DELETE")


@dataclass(frozen=True)
class Endpoint:
    name: str
    methods: tuple[str, ...]
    kwargs: tuple[str, ...] = ()
    # The organization comes from the URL instead of the session.
    organization_in_url: bool = False
    # A member's own data (saved filters): every role writes its own, never others'.
    personal: bool = False


ENDPOINTS = (
    Endpoint("organization-members", ("GET",), ("organization_id",), True),
    Endpoint("organization-member-update", ("PATCH",), ("organization_id", "membership_id"), True),
    Endpoint("organization-invitations", ("GET", "POST"), ("organization_id",), True),
    Endpoint("organization-security", ("GET", "PATCH")),
    Endpoint("store-list-create", ("GET", "POST")),
    Endpoint("store-detail", ("GET", "PATCH"), ("store_id",)),
    Endpoint("store-email-preview", ("GET",), ("store_id",)),
    Endpoint("store-logo", ("POST", "DELETE"), ("store_id",)),
    Endpoint("store-checkout-settings", ("GET", "PATCH"), ("store_id",)),
    Endpoint("store-shipping-methods", ("GET", "POST"), ("store_id",)),
    Endpoint("store-shipping-method-detail", ("PATCH", "DELETE"), ("store_id", "method_id")),
    Endpoint("store-attributes", ("GET", "POST"), ("store_id",)),
    Endpoint("store-attribute-detail", ("PATCH", "DELETE"), ("store_id", "attribute_id")),
    Endpoint("store-discount-codes", ("GET", "POST"), ("store_id",)),
    Endpoint("store-discount-code-detail", ("PATCH", "DELETE"), ("store_id", "discount_id")),
    Endpoint("store-invoice-settings", ("GET", "PATCH"), ("store_id",)),
    Endpoint("store-domain", ("GET", "PUT", "DELETE"), ("store_id",)),
    Endpoint("store-domain-check", ("POST",), ("store_id",)),
    Endpoint("order-invoice", ("GET", "POST"), ("order_id",)),
    Endpoint("order-invoice-pdf", ("GET",), ("order_id",)),
    Endpoint("order-correction-pdf", ("GET",), ("order_id", "correction_id")),
    Endpoint("order-shipments", ("GET", "POST"), ("order_id",)),
    Endpoint("order-shipment-options", ("GET",), ("order_id",)),
    Endpoint("shipping-carriers", ("GET",)),
    Endpoint("shipment-label", ("GET",), ("shipment_id",)),
    Endpoint("shipment-refresh", ("POST",), ("shipment_id",)),
    Endpoint("shipment-status", ("POST",), ("shipment_id",)),
    Endpoint("product-list-create", ("GET", "POST")),
    Endpoint("product-detail", ("GET", "PATCH", "DELETE"), ("product_id",)),
    Endpoint("product-variants", ("GET", "POST"), ("product_id",)),
    Endpoint("product-variant-detail", ("PATCH", "DELETE"), ("variant_id",)),
    Endpoint("variant-prices", ("GET", "POST"), ("variant_id",)),
    Endpoint("variant-price-detail", ("PATCH",), ("variant_id", "price_id")),
    Endpoint("product-images", ("GET", "POST"), ("product_id",)),
    Endpoint("product-image-detail", ("PATCH", "DELETE"), ("image_id",)),
    Endpoint("product-image-content", ("GET",), ("image_id",)),
    Endpoint("category-list-create", ("GET", "POST")),
    Endpoint("category-detail", ("GET", "PATCH", "DELETE"), ("category_id",)),
    Endpoint("warehouse-list-create", ("GET", "POST")),
    Endpoint("warehouse-detail", ("PATCH",), ("warehouse_id",)),
    Endpoint("inventory-list", ("GET",)),
    Endpoint("inventory-movements", ("GET",)),
    Endpoint("inventory-adjustment", ("POST",)),
    Endpoint("inventory-variants", ("GET",)),
    Endpoint("exchange-products-export", ("GET",)),
    Endpoint("exchange-products-import", ("POST",)),
    Endpoint("exchange-stock-export", ("GET",)),
    Endpoint("exchange-stock-import", ("POST",)),
    Endpoint("exchange-orders-export", ("GET",)),
    Endpoint("exchange-history", ("GET",)),
    Endpoint("integration-api-keys", ("GET", "POST")),
    Endpoint("integration-api-key-detail", ("DELETE",), ("key_id",)),
    Endpoint("activity-list", ("GET",)),
    Endpoint("privacy-settings", ("GET", "PATCH")),
    Endpoint("privacy-customer-export", ("GET",), ("customer_id",)),
    Endpoint("privacy-customer-anonymize", ("POST",), ("customer_id",)),
    Endpoint("activity-object-types", ("GET",)),
    Endpoint("global-search", ("GET",)),
    Endpoint("saved-filter-list-create", ("GET", "POST"), personal=True),
    Endpoint("saved-filter-detail", ("PATCH", "DELETE"), ("filter_id",), personal=True),
    Endpoint("notification-list", ("GET",)),
    Endpoint("notification-read", ("POST",), personal=True),
    Endpoint("notification-settings", ("GET", "PATCH")),
    Endpoint("onboarding-checklist", ("GET",)),
    Endpoint("onboarding-dismiss", ("POST",)),
    Endpoint("report-periods", ("GET",)),
    Endpoint("report-products", ("GET",)),
    Endpoint("report-payments", ("GET",)),
    Endpoint("report-export", ("GET",)),
    Endpoint("integration-webhook-events", ("GET",)),
    Endpoint("integration-webhooks", ("GET", "POST")),
    Endpoint("integration-webhook-detail", ("PATCH", "DELETE"), ("endpoint_id",)),
    Endpoint("integration-webhook-rotate-secret", ("POST",), ("endpoint_id",)),
    Endpoint("integration-webhook-test", ("POST",), ("endpoint_id",)),
    Endpoint("integration-webhook-deliveries", ("GET",), ("endpoint_id",)),
    Endpoint("integration-webhook-delivery-retry", ("POST",), ("webhook_delivery_id",)),
    Endpoint("customer-list-create", ("GET", "POST")),
    Endpoint("customer-detail", ("GET", "PATCH"), ("customer_id",)),
    Endpoint("customer-address-list-create", ("GET", "POST"), ("customer_id",)),
    Endpoint("customer-address-detail", ("GET", "PATCH", "DELETE"), ("customer_id", "address_id")),
    Endpoint("order-stats", ("GET",)),
    Endpoint("order-settings", ("GET", "PATCH")),
    Endpoint("review-list", ("GET",)),
    Endpoint("review-moderate", ("POST",), ("review_id",)),
    Endpoint("review-reply", ("PATCH",), ("review_id",)),
    Endpoint("order-bulk-status", ("POST",)),
    Endpoint("product-bulk-status", ("POST",)),
    Endpoint("product-bulk-prices", ("POST",)),
    Endpoint("order-list-create", ("GET", "POST")),
    Endpoint("order-detail", ("GET", "PATCH"), ("order_id",)),
    Endpoint("order-mark-paid", ("POST",), ("order_id",)),
    Endpoint("order-refunds", ("GET", "POST"), ("order_id",)),
    Endpoint("product-digital-assets", ("GET", "POST"), ("product_id",)),
    Endpoint("digital-asset-detail", ("PATCH", "DELETE"), ("asset_id",)),
    Endpoint("digital-asset-file", ("GET", "POST"), ("asset_id",)),
    Endpoint("order-digital-deliveries", ("GET", "POST"), ("order_id",)),
    Endpoint("digital-delivery-detail", ("GET", "PATCH"), ("delivery_id",)),
)

# API URLs that are not merchant-panel data endpoints, with the reason.
NOT_TENANT_SCOPED = {
    "organization-list-create": "lists or creates the user's own organizations",
    "invitation-accept": "authorized by the invitation token and the verified email",
    "shipping-webhook": "public carrier webhook, verified by the carrier's adapter",
}
NOT_PANEL_PREFIXES = (
    "api/v1/identity/",
    "api/v1/storefront/",
    # Provider webhooks: public, authenticated by the provider's signature.
    "api/v1/payments/",
)

# Models with an `organization` field that are not tenant data reached through panel views.
ORGANIZATION_MODELS_WITHOUT_TENANT_QUERYSET = {
    "organizations.Membership": "managed through the organization in the URL",
    "organizations.Invitation": "managed through the organization in the URL",
    "events.OutboxEvent": "infrastructure; organization is optional",
}


def build_graph(organization, owner, prefix):
    """One of everything a panel endpoint can touch, owned by `organization`."""
    store = Store.objects.create(
        organization=organization, name=f"{prefix} store", slug=f"{prefix}-store"
    )
    category = Category.objects.create(
        organization=organization, store=store, name=f"{prefix} cat", slug=f"{prefix}-cat"
    )
    product = Product.objects.create(
        organization=organization,
        store=store,
        name=f"{prefix} mug",
        slug=f"{prefix}-mug",
        status=Product.Status.ACTIVE,
        created_by=owner,
    )
    ProductCategory.objects.create(organization=organization, product=product, category=category)
    variant = ProductVariant.objects.create(
        organization=organization, product=product, sku=f"{prefix.upper()}-1"
    )
    price = Price.objects.create(
        organization=organization, variant=variant, amount=Decimal("10.00"), currency="PLN"
    )
    image = ProductImage.objects.create(
        organization=organization,
        product=product,
        storage_key=f"test/{prefix}.png",
        original_filename=f"{prefix}.png",
        content_type="image/png",
        size_bytes=4,
        width=1,
        height=1,
        created_by=owner,
    )
    warehouse = Warehouse.objects.create(
        organization=organization, name=f"{prefix} wh", slug=f"{prefix}-wh"
    )
    StockItem.objects.create(
        organization=organization, warehouse=warehouse, variant=variant, quantity=5
    )
    customer = Customer.objects.create(organization=organization, email=f"{prefix}@example.com")
    address = CustomerAddress.objects.create(
        customer=customer,
        address_type=CustomerAddress.Type.SHIPPING,
        first_name="Ann",
        line1="Street 1",
        city="Warsaw",
        postal_code="00-001",
        country_code="PL",
    )
    order = Order.objects.create(
        organization=organization, store=store, customer=customer, currency="PLN"
    )
    method = ShippingMethod.objects.create(
        store=store, code=f"{prefix}-courier", name="Courier", price=Decimal("15.00")
    )
    discount = DiscountCode.objects.create(
        organization=organization,
        store=store,
        code=f"{prefix}-TEN".upper(),
        kind=DiscountCode.Kind.PERCENT,
        value=Decimal("10"),
    )
    item = OrderItem.objects.create(
        order=order,
        variant=variant,
        product_name="E-book",
        sku="EB",
        product_type="digital",
        quantity=1,
        unit_price=Decimal("10.00"),
    )
    asset = DigitalAsset.objects.create(
        organization=organization,
        product=product,
        name=f"{prefix} file",
        storage_key=f"test/{prefix}.pdf",
        original_filename=f"{prefix}.pdf",
        content_type="application/pdf",
        size_bytes=4,
        sha256="0" * 64,
        created_by=owner,
    )
    delivery = DigitalDelivery.objects.create(
        organization=organization, order=order, order_item=item, asset=asset, download_limit=5
    )
    payment = Payment.objects.create(
        organization=organization,
        order=order,
        provider="bank_transfer",
        status=Payment.Status.PAID,
        amount=Decimal("10.00"),
        currency="PLN",
    )
    refund = Refund.objects.create(
        organization=organization,
        payment=payment,
        amount=Decimal("1.00"),
        currency="PLN",
        reason="Damaged",
        status=Refund.Status.SUCCEEDED,
    )
    breakdown = [{"rate": "23.00", "gross": "10.00", "net": "8.13", "vat": "1.87"}]
    invoice = Invoice.objects.create(
        organization=organization,
        store=store,
        order=order,
        number=f"{prefix.upper()}/1/2026",
        year=2026,
        sequence=1,
        issue_date="2026-01-02",
        sale_date="2026-01-02",
        locale="pl-PL",
        currency="PLN",
        seller={"name": prefix},
        buyer={"name": "Ann"},
        lines=[],
        tax_breakdown=breakdown,
        total_net=Decimal("8.13"),
        total_vat=Decimal("1.87"),
        total_gross=Decimal("10.00"),
    )
    correction = InvoiceCorrection.objects.create(
        organization=organization,
        store=store,
        invoice=invoice,
        refund=refund,
        number=f"K{prefix.upper()}/1/2026",
        year=2026,
        sequence=1,
        issue_date="2026-01-03",
        reason="Damaged",
        rows=[],
        total_net=Decimal("-0.81"),
        total_vat=Decimal("-0.19"),
        total_gross=Decimal("-1.00"),
    )
    attribute = Attribute.objects.create(
        organization=organization, store=store, code="size", name="Size"
    )
    AttributeValue.objects.create(attribute=attribute, value="M")
    shipment = Shipment.objects.create(
        organization=organization,
        order=order,
        carrier="manual",
        service="address",
        status=Shipment.Status.IN_TRANSIT,
        tracking_number=f"{prefix.upper()}123",
    )
    api_key, _ = create_key(
        organization, name=f"{prefix} ERP", role="viewer", expires_at=None, created_by=owner
    )
    webhook = WebhookEndpoint.objects.create(
        organization=organization,
        url=f"https://{prefix}.example.com/hooks",
        events=["order.paid"],
        secret=f"whsec_{prefix}",
    )
    webhook_delivery = WebhookDelivery.objects.create(
        organization=organization,
        endpoint=webhook,
        event_id=uuid.uuid4(),
        event_type="order.paid",
        payload={},
        status=WebhookDelivery.Status.FAILED,
    )
    saved_filter = SavedFilter.objects.create(
        organization=organization,
        owner=owner,
        list_name=SavedFilter.List.ORDERS,
        name=f"{prefix} paid",
        query={"payment_status": "paid"},
        shared=True,
    )
    review = Review.objects.create(
        organization=organization,
        store=store,
        product=product,
        buyer=BuyerAccount.objects.create(subject=f"{prefix}-buyer", email=f"{prefix}@buyer.test"),
        order=order,
        author_name=f"{prefix} buyer",
        rating=4,
        title=f"{prefix} review",
        body="Good.",
    )
    Notification.objects.create(
        organization=organization,
        user=owner,
        kind=Notification.Kind.ORDER_PLACED,
        params={"number": order.number},
        link=f"/orders/{order.id}",
    )
    return {
        "organization_id": organization.id,
        "filter_id": saved_filter.id,
        "key_id": api_key.id,
        "endpoint_id": webhook.id,
        "webhook_delivery_id": webhook_delivery.id,
        "store_id": store.id,
        "category_id": category.id,
        "product_id": product.id,
        "variant_id": variant.id,
        "price_id": price.id,
        "image_id": image.id,
        "warehouse_id": warehouse.id,
        "customer_id": customer.id,
        "address_id": address.id,
        "order_id": order.id,
        "review_id": review.id,
        "method_id": method.id,
        "discount_id": discount.id,
        "asset_id": asset.id,
        "delivery_id": delivery.id,
        "correction_id": correction.id,
        "shipment_id": shipment.id,
        "attribute_id": attribute.id,
    }


def tenant_models():
    return [
        model
        for model in apps.get_models()
        if isinstance(model._default_manager.get_queryset(), TenantQuerySet)
    ]


def snapshot(organization_id):
    """Every row of every tenant model (plus child tables) for one organization."""
    data = {}
    for model in tenant_models():
        rows = model.objects.for_organization(organization_id).order_by("pk").values()
        data[model._meta.label] = [dict(row) for row in rows]
    data["addresses"] = list(
        CustomerAddress.objects.filter(customer__organization_id=organization_id)
        .order_by("pk")
        .values()
    )
    data["shipping"] = list(
        ShippingMethod.objects.filter(store__organization_id=organization_id)
        .order_by("pk")
        .values()
    )
    return data


class TenantIsolationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(email="owner-a@example.com", password="x")
        cls.viewer = User.objects.create_user(email="viewer-a@example.com", password="x")
        cls.owner_b = User.objects.create_user(email="owner-b@example.com", password="x")
        cls.org_a = Organization.objects.create(name="A", slug="org-a", status="active")
        cls.org_b = Organization.objects.create(name="B", slug="org-b", status="active")
        Membership.objects.create(
            organization=cls.org_a, user=cls.owner, role=Membership.Role.OWNER, status="active"
        )
        Membership.objects.create(
            organization=cls.org_a, user=cls.viewer, role=Membership.Role.VIEWER, status="active"
        )
        membership_b = Membership.objects.create(
            organization=cls.org_b, user=cls.owner_b, role=Membership.Role.OWNER, status="active"
        )
        cls.a = build_graph(cls.org_a, cls.owner, "a")
        cls.b = build_graph(cls.org_b, cls.owner_b, "b")
        cls.a["membership_id"] = membership_b.id  # never used for A; keeps kwargs complete
        cls.b["membership_id"] = membership_b.id
        cls.b_ids = {str(value) for value in cls.b.values()}

    def client_for(self, user, organization=None):
        client = APIClient()
        client.force_authenticate(user=user)
        if organization is not None:
            session = client.session
            session["active_organization_id"] = str(organization.id)
            session.save()
        return client

    def url(self, endpoint, ids):
        return reverse(endpoint.name, kwargs={key: ids[key] for key in endpoint.kwargs})

    def foreign_payload(self):
        """A payload that points every reference at organization B."""
        b = self.b
        return {
            "name": "Injected",
            "slug": "injected",
            "sku": "INJECTED-1",
            "email": "injected@example.com",
            "role": "viewer",
            "status": "suspended",
            "store_id": str(b["store_id"]),
            "category_ids": [str(b["category_id"])],
            "parent_id": str(b["category_id"]),
            "customer_id": str(b["customer_id"]),
            "warehouse_id": str(b["warehouse_id"]),
            "variant_id": str(b["variant_id"]),
            "delta": 1,
            "reason": "test",
            "amount": "1.00",
            "currency": "EUR",
            "items": [{"variant_id": str(b["variant_id"]), "quantity": 1}],
            "lines": [{"variant_id": str(b["variant_id"]), "quantity": 1}],
            "action": "renew",
            "download_limit": 1,
            # Bulk actions (plan U3.14) on B's products and orders.
            "product_ids": [str(b["product_id"])],
            "order_ids": [str(b["order_id"])],
            "mode": "set",
            "value": "1.00",
        }

    def foreign_query(self):
        b = self.b
        return {
            "store_id": str(b["store_id"]),
            "customer_id": str(b["customer_id"]),
            "warehouse_id": str(b["warehouse_id"]),
            "variant_id": str(b["variant_id"]),
        }

    def call(self, client, method, url, payload=None):
        if method == "GET":
            return client.get(url, self.foreign_query())
        return client.generic(
            method, url, json.dumps(payload or {}), content_type="application/json"
        )

    def test_every_panel_endpoint_is_covered(self):
        def walk(resolver, prefix=""):
            for pattern in resolver.url_patterns:
                if isinstance(pattern, URLResolver):
                    yield from walk(pattern, prefix + str(pattern.pattern))
                elif isinstance(pattern, URLPattern):
                    yield prefix + str(pattern.pattern), pattern.name

        # Extensions test the isolation of their own endpoints (docs/extensions.md).
        extension_prefixes = tuple(
            f"api/v1/{config.get_api_prefix()}/"
            for config in extension_configs()
            if config.api_urls
        )
        panel_names = {
            name
            for route, name in walk(get_resolver())
            if route.startswith("api/v1/")
            and not route.startswith(NOT_PANEL_PREFIXES + extension_prefixes)
        }
        covered = {endpoint.name for endpoint in ENDPOINTS} | set(NOT_TENANT_SCOPED)
        self.assertEqual(
            panel_names - covered,
            set(),
            "Add the new panel endpoint to ENDPOINTS in this test.",
        )
        self.assertEqual(covered - panel_names, set(), "ENDPOINTS lists a URL that is gone.")

    def test_a_member_cannot_reach_another_organizations_data(self):
        client = self.client_for(self.owner, self.org_a)
        before = snapshot(self.org_b.id)
        for endpoint in ENDPOINTS:
            for method in endpoint.methods:
                with self.subTest(endpoint=endpoint.name, method=method):
                    response = self.call(
                        client, method, self.url(endpoint, self.b), self.foreign_payload()
                    )
                    body = response.content.decode("utf-8", errors="replace")
                    if response.status_code < 400:
                        # A success may never carry B's data. (Errors may echo the IDs the
                        # client sent, e.g. "Invalid pk ... does not exist", which reveals
                        # nothing: a random UUID gets the same answer.)
                        leaked = sorted(i for i in self.b_ids if i in body)
                        self.assertEqual(leaked, [], f"{response.status_code}: {body[:300]}")
                    if endpoint.kwargs:
                        # B's objects do not exist for A, so a request on them never succeeds.
                        self.assertGreaterEqual(response.status_code, 400, body[:300])
        self.assertEqual(snapshot(self.org_b.id), before, "Organization B's data changed.")

    def test_foreign_keys_never_cross_organizations(self):
        # Try to link A's new objects to B's objects through every create endpoint first.
        client = self.client_for(self.owner, self.org_a)
        for endpoint in ENDPOINTS:
            if "POST" in endpoint.methods and not endpoint.organization_in_url:
                self.call(client, "POST", self.url(endpoint, self.a), self.foreign_payload())

        for model in tenant_models():
            for field in model._meta.get_fields():
                related = getattr(field, "related_model", None)
                if not (
                    isinstance(field, models.ForeignKey)
                    and related is not None
                    and related in tenant_models()
                ):
                    continue
                with self.subTest(model=model._meta.label, field=field.name):
                    crossing = (
                        model.objects.filter(**{f"{field.name}__isnull": False})
                        .exclude(**{f"{field.name}__organization": F("organization")})
                        .count()
                    )
                    self.assertEqual(crossing, 0)

    def test_a_viewer_cannot_write_anything(self):
        client = self.client_for(self.viewer, self.org_a)
        own = {**self.a, "organization_id": self.org_a.id}
        before = snapshot(self.org_a.id)
        for endpoint in ENDPOINTS:
            for method in endpoint.methods:
                if method not in UNSAFE:
                    continue
                with self.subTest(endpoint=endpoint.name, method=method):
                    response = self.call(client, method, self.url(endpoint, own), {"name": "x"})
                    if endpoint.personal:
                        # Allowed for the viewer's own data (any status). The owner's data
                        # must stay as it was: the snapshot below checks it.
                        continue
                    else:
                        self.assertEqual(response.status_code, 403, response.content[:300])
        self.assertEqual(snapshot(self.org_a.id), before)

    def test_without_a_selected_organization_every_session_endpoint_answers_400(self):
        client = self.client_for(self.owner)  # signed in, nothing selected
        for endpoint in ENDPOINTS:
            if endpoint.organization_in_url:
                continue
            for method in endpoint.methods:
                with self.subTest(endpoint=endpoint.name, method=method):
                    response = self.call(client, method, self.url(endpoint, self.a))
                    self.assertEqual(response.status_code, 400, response.content[:300])

    def test_a_required_second_factor_guards_every_endpoint(self):
        # Plan U2.14: the owner's session signed in with a password only.
        Organization.objects.filter(pk=self.org_a.pk).update(require_two_factor=True)
        client = self.client_for(self.owner, self.org_a)
        own = {**self.a, "organization_id": self.org_a.id}
        before = snapshot(self.org_a.id)
        for endpoint in ENDPOINTS:
            for method in endpoint.methods:
                with self.subTest(endpoint=endpoint.name, method=method):
                    response = self.call(client, method, self.url(endpoint, own), {"name": "x"})
                    self.assertEqual(response.status_code, 403, response.content[:300])
                    self.assertEqual(response.json()["code"], "two_factor_required")
        self.assertEqual(snapshot(self.org_a.id), before)

    def test_a_suspended_member_loses_access_immediately(self):
        client = self.client_for(self.owner, self.org_a)
        self.assertEqual(client.get(reverse("store-list-create")).status_code, 200)
        Membership.objects.filter(organization=self.org_a, user=self.owner).update(
            status=Membership.Status.SUSPENDED
        )
        self.assertEqual(client.get(reverse("store-list-create")).status_code, 400)

    def test_every_organization_model_uses_the_tenant_queryset(self):
        missing = []
        for model in apps.get_models():
            field_names = {field.name for field in model._meta.get_fields()}
            label = model._meta.label
            if (
                "organization" not in field_names
                or label in ORGANIZATION_MODELS_WITHOUT_TENANT_QUERYSET
            ):
                continue
            if not isinstance(model._default_manager.get_queryset(), TenantQuerySet):
                missing.append(label)
        self.assertEqual(missing, [], "Use `objects = TenantManager()` on these models.")
