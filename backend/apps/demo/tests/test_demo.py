from unittest import mock

from django.core import mail
from django.db.models import Sum
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockItem
from backend.apps.catalog.models import Product, ProductImage
from backend.apps.demo.mail import DemoSafeEmailBackend, allowed
from backend.apps.demo.services import demo_account, reset_demo
from backend.apps.digital.models import DigitalAsset, DigitalDelivery
from backend.apps.discounts.models import DiscountCode
from backend.apps.identity.models import ExternalIdentity
from backend.apps.orders.models import Order, OrderItem
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments.models import Payment


@mock.patch("backend.apps.demo.seed.delete_private_object")
@mock.patch("backend.apps.demo.seed.upload_private_object")
@override_settings(OUTBOX_DISPATCH_ON_COMMIT=False)
class SeedTests(TestCase):
    def setUp(self):
        # Renditions read the stored originals; their own tests are in catalog.
        patcher = mock.patch("backend.apps.demo.seed.make_renditions")
        self.make_renditions = patcher.start()
        self.addCleanup(patcher.stop)

    def test_seed_builds_a_consistent_shop(self, upload, delete):
        organization = reset_demo(with_keycloak=False)
        self.assertEqual(self.make_renditions.call_count, 14)  # one call per product image

        self.assertEqual(organization.slug, "kramio-demo")
        products = Product.objects.filter(organization=organization)
        self.assertEqual(products.count(), 14)
        self.assertEqual(ProductImage.objects.filter(organization=organization).count(), 14)
        self.assertEqual(DigitalAsset.objects.filter(organization=organization).count(), 2)
        self.assertEqual(
            set(
                DiscountCode.objects.filter(organization=organization).values_list(
                    "code", flat=True
                )
            ),
            {"WELCOME10", "FREESHIP"},
        )
        self.assertEqual(upload.call_count, 16)  # 14 images + 2 PDFs

        orders = Order.objects.filter(organization=organization)
        self.assertEqual(orders.count(), 45)
        # Every paid order has a paid payment for its total.
        for order in orders.filter(payment_status=Order.PaymentStatus.PAID):
            payment = order.payments.get()
            self.assertEqual(payment.status, Payment.Status.PAID)
            self.assertEqual(payment.amount, order.grand_total)
        # Confirmed physical orders reserve exactly their quantities.
        reserved = StockItem.objects.filter(organization=organization).aggregate(
            total=Sum("reserved_quantity")
        )["total"]
        expected = OrderItem.objects.filter(
            order__organization=organization,
            order__status=Order.Status.CONFIRMED,
            product_type="physical",
        ).aggregate(total=Sum("quantity"))["total"]
        self.assertEqual(reserved, expected or 0)
        # Paid digital lines received their downloads.
        paid_digital = OrderItem.objects.filter(
            order__organization=organization,
            order__payment_status=Order.PaymentStatus.PAID,
            product_type="digital",
        ).count()
        self.assertEqual(
            DigitalDelivery.objects.filter(organization=organization).count(), paid_digital
        )
        # Orders are spread over the last 30 days for the dashboard.
        days = {order.created_at.date() for order in orders}
        self.assertGreater(len(days), 10)

    def test_reset_replaces_the_demo_and_the_demo_accounts_own_organizations(self, upload, delete):
        first = reset_demo(with_keycloak=False)
        demo_user = User.objects.get(email="demo@example.com")
        own = Organization.objects.create(name="Visitor test", slug="visitor", status="active")
        Membership.objects.create(organization=own, user=demo_user, role="owner", status="active")
        shared = Organization.objects.create(name="Shared", slug="shared", status="active")
        Membership.objects.create(
            organization=shared, user=demo_user, role="owner", status="active"
        )
        other = User.objects.create_user(email="someone@example.com", password="x")
        Membership.objects.create(organization=shared, user=other, role="admin", status="active")
        old_images = set(
            ProductImage.objects.filter(organization=first).values_list("storage_key", flat=True)
        )

        second = reset_demo(with_keycloak=False)

        self.assertNotEqual(first.pk, second.pk)
        self.assertFalse(Organization.objects.filter(pk__in=[first.pk, own.pk]).exists())
        self.assertTrue(Organization.objects.filter(pk=shared.pk).exists())  # not only the demo's
        deleted = {call.args[0] for call in delete.call_args_list}
        self.assertTrue(old_images <= deleted)
        self.assertEqual(User.objects.filter(email="demo@example.com").count(), 1)

    def test_a_developer_can_own_the_demo_without_losing_other_organizations(self, upload, delete):
        developer = User.objects.create_user(email="dev@example.com", password="x")
        mine = Organization.objects.create(name="Mine", slug="mine", status="active")
        Membership.objects.create(organization=mine, user=developer, role="owner", status="active")

        reset_demo(owner=developer)
        reset_demo(owner=developer)

        self.assertTrue(Organization.objects.filter(pk=mine.pk).exists())
        self.assertEqual(Organization.objects.filter(slug="kramio-demo").count(), 1)
        self.assertFalse(User.objects.filter(email="demo@example.com").exists())


@override_settings(KEYCLOAK_ISSUER="http://keycloak.test/realms/kramio")
class DemoAccountTests(TestCase):
    @mock.patch("backend.apps.demo.services.keycloak.ensure_user", return_value="kc-subject-1")
    def test_the_keycloak_account_is_linked_once(self, ensure_user):
        first = demo_account()
        second = demo_account()

        self.assertEqual(first, second)
        ensure_user.assert_called_with("demo@example.com", "kramio-demo", "Demo", "Merchant")
        identity = ExternalIdentity.objects.get(user=first)
        self.assertEqual(
            (identity.issuer, identity.subject),
            ("http://keycloak.test/realms/kramio", "kc-subject-1"),
        )


class DemoModeTests(TestCase):
    def test_only_example_addresses_are_allowed(self):
        self.assertTrue(allowed("buyer@example.com"))
        self.assertTrue(allowed("Name <x@shop.test>"))
        self.assertFalse(allowed("someone@gmail.com"))
        self.assertFalse(allowed("example.com@gmail.com"))

    def test_demo_mail_backend_drops_real_recipients(self):
        # Built by settings.MAILERS outside tests; the filter needs no SMTP options.
        backend = DemoSafeEmailBackend.__new__(DemoSafeEmailBackend)
        message = mail.EmailMessage(
            "Hi", "Body", "shop@example.com", ["a@gmail.com", "b@example.com"]
        )
        with mock.patch(
            "django.core.mail.backends.smtp.EmailBackend.send_messages", return_value=1
        ) as send:
            backend.send_messages([message])
        self.assertEqual(send.call_args.args[0][0].to, ["b@example.com"])

        only_real = mail.EmailMessage("Hi", "Body", "shop@example.com", ["a@gmail.com"])
        with mock.patch("django.core.mail.backends.smtp.EmailBackend.send_messages") as send:
            self.assertEqual(backend.send_messages([only_real]), 0)
        send.assert_not_called()

    def test_demo_invitations_accept_only_example_addresses(self):
        owner = User.objects.create_user(email="owner@example.com", password="x")
        organization = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=organization, user=owner, role="owner", status="active"
        )
        client = APIClient()
        client.force_authenticate(user=owner)
        url = f"/api/v1/organizations/{organization.id}/invitations/"

        with override_settings(DEMO_MODE=True):
            refused = client.post(url, {"email": "real@gmail.com", "role": "sales"}, format="json")
            accepted = client.post(
                url, {"email": "friend@example.com", "role": "sales"}, format="json"
            )

        self.assertEqual(refused.status_code, 400)
        self.assertIn("example.com", str(refused.json()))
        self.assertEqual(accepted.status_code, 201, accepted.content)
        with override_settings(DEMO_MODE=False):
            self.assertEqual(
                client.post(
                    url, {"email": "real@gmail.com", "role": "sales"}, format="json"
                ).status_code,
                201,
            )
