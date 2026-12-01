import uuid
from datetime import date
from decimal import Decimal
from unittest import mock

from django.core import mail
from django.db import transaction
from django.test import Client, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockItem
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.checkout.tax import vat_included
from backend.apps.checkout.tests.test_checkout import ADDRESS, deliver_inline
from backend.apps.discounts.models import DiscountCode
from backend.apps.discounts.tests.test_discounts import DiscountTestCase
from backend.apps.events import services as events
from backend.apps.invoices.models import Invoice, InvoiceCorrection, InvoiceSettings
from backend.apps.invoices.services import InvoiceError, correct_refund, issue_invoice
from backend.apps.orders.models import Order
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments.models import Refund
from backend.apps.payments.services import mark_paid, request_refund
from backend.apps.stores.models import Store

SELLER = {
    "seller_name": "Kawa Sp. z o.o.",
    "seller_address": "ul. Prosta 1\n00-001 Warszawa",
    "seller_tax_id": "5260250274",
    "place_of_issue": "Warszawa",
}


@override_settings(CHECKOUT_FAKE_PAYMENTS=True)
class InvoiceTestCase(DiscountTestCase):
    """A store with a 100.00 mug (store rate 23 %) and a 30.00 book (5 %)."""

    def setUp(self):
        super().setUp()
        book = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Książka",
            slug="ksiazka",
            status=Product.Status.ACTIVE,
            vat_rate_percent=Decimal("5"),
            created_by=self.owner,
        )
        self.book = ProductVariant.objects.create(organization=self.org, product=book, sku="BOOK")
        Price.objects.create(
            organization=self.org, variant=self.book, amount=Decimal("30.00"), currency="PLN"
        )
        StockItem.objects.create(
            organization=self.org,
            warehouse=StockItem.objects.get(variant=self.variant).warehouse,
            variant=self.book,
            quantity=50,
        )
        self.base = f"/api/v1/storefront/stores/{self.store.id}"
        self.panel = APIClient()
        self.panel.force_authenticate(user=self.owner)
        session = self.panel.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def configure(self, store=None, **values):
        InvoiceSettings.objects.update_or_create(
            store=store or self.store, defaults={**SELLER, **values}
        )

    def order(self, *, invoice=True, paid=True, code="", email="anna@example.com"):
        """Place an order through the storefront API; returns (order, guest token)."""
        buyer = Client(enforce_csrf_checks=True)
        buyer.get(f"{self.base}/cart/")
        csrf = {"HTTP_X_CSRFTOKEN": buyer.cookies["csrftoken"].value}
        for variant in (self.variant, self.book):
            buyer.post(
                f"{self.base}/cart/items/",
                {"variant_id": str(variant.id), "quantity": 1},
                content_type="application/json",
                **csrf,
            )
        response = buyer.post(
            f"{self.base}/checkout/",
            {
                "email": email,
                "first_name": "Anna",
                "last_name": "Nowak",
                "shipping_method": "courier",
                "payment_method": "bank_transfer",
                "shipping_address": {**ADDRESS, "company": "Nowak i Syn"},
                "invoice_requested": invoice,
                "buyer_tax_id": "1234563218" if invoice else "",
                "accept_terms": True,
                "discount_code": code,
            },
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            **csrf,
        )
        self.assertEqual(response.status_code, 201, response.content)
        order = Order.objects.get(pk=response.json()["order"]["id"])
        if paid:
            with transaction.atomic():
                mark_paid(Order.objects.select_for_update().get(pk=order.pk))
        return order, response.json()["access_token"]

    def deliver(self):
        # Twice: the order.paid handler records invoice.issued, delivered in the next round.
        events.dispatch_pending(enqueue=deliver_inline)
        events.dispatch_pending(enqueue=deliver_inline)


class AutomaticInvoiceTests(InvoiceTestCase):
    def test_paid_order_with_a_request_gets_an_invoice_by_email(self):
        self.configure()
        order, _ = self.order()

        self.deliver()

        invoice = Invoice.objects.get(order=order)
        self.assertRegex(invoice.number, r"^FV/1/\d{4}$")
        self.assertEqual(invoice.buyer["name"], "Nowak i Syn")
        self.assertEqual(invoice.buyer["tax_id"], "1234563218")
        self.assertEqual(invoice.seller["tax_id"], "5260250274")
        message = next(m for m in mail.outbox if m.subject.startswith("Faktura FV"))
        self.assertEqual(message.to, ["anna@example.com"])
        name, content, mimetype = message.attachments[0]
        self.assertEqual(
            (name, mimetype), (invoice.number.replace("/", "-") + ".pdf", "application/pdf")
        )
        self.assertTrue(content.startswith(b"%PDF"))

    def test_no_request_no_invoice(self):
        self.configure()
        order, _ = self.order(invoice=False)

        self.deliver()

        self.assertFalse(Invoice.objects.exists())

    def test_incomplete_seller_settings_skip_the_automatic_invoice(self):
        order, _ = self.order()

        with self.assertLogs("backend.apps.invoices.services", "WARNING"):
            self.deliver()

        self.assertFalse(Invoice.objects.exists())
        response = self.panel.post(f"/api/v1/orders/{order.id}/invoice/")
        self.assertEqual(response.status_code, 409)
        self.assertIn("invoice settings", response.data["detail"])


class InvoiceContentTests(InvoiceTestCase):
    def test_lines_and_totals_match_the_order(self):
        self.configure()
        DiscountCode.objects.create(
            organization=self.org, store=self.store, code="TEN", kind="percent", value=10
        )
        order, _ = self.order(code="TEN")

        invoice, created = issue_invoice(order)

        self.assertTrue(created)
        self.assertEqual(invoice.total_gross, order.grand_total)  # 130 - 13 + 16.99
        self.assertEqual(invoice.total_vat, order.tax_total)
        self.assertEqual(invoice.total_net + invoice.total_vat, invoice.total_gross)
        self.assertEqual(sum(Decimal(line["gross"]) for line in invoice.lines), invoice.total_gross)
        names = [line["name"] for line in invoice.lines]
        self.assertEqual(
            names, ["Kubek", "Książka", "discount:TEN", "discount:TEN", "shipping:Courier"]
        )
        discount_rates = [line["rate"] for line in invoice.lines if line["name"] == "discount:TEN"]
        self.assertEqual(discount_rates, ["23.00", "5.00"])
        self.assertEqual(invoice.tax_breakdown, order.tax_breakdown)

    def test_invoice_keeps_its_content_when_the_store_changes(self):
        self.configure()
        order, _ = self.order()
        invoice, _ = issue_invoice(order)
        pdf_before = self.panel.get(f"/api/v1/orders/{order.id}/invoice/pdf/").content

        self.configure(seller_name="New name")
        self.book.product.name = "Renamed"
        self.book.product.save()

        invoice.refresh_from_db()
        self.assertEqual(invoice.seller["name"], "Kawa Sp. z o.o.")
        self.assertEqual(
            self.panel.get(f"/api/v1/orders/{order.id}/invoice/pdf/").content, pdf_before
        )

    def test_pdf_in_english_for_other_locales(self):
        self.store.default_locale = "en-GB"
        self.store.save()
        self.configure()
        order, _ = self.order()

        invoice, _ = issue_invoice(order)
        response = self.panel.get(f"/api/v1/orders/{order.id}/invoice/pdf/")

        self.assertEqual(invoice.locale, "en-GB")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn(b"FV-1-", response["Content-Disposition"].encode())


class NumberingTests(InvoiceTestCase):
    def test_numbers_run_per_store_and_year_without_gaps(self):
        self.configure(number_prefix="FA")
        first, _ = self.order()
        second, _ = self.order(email="ben@example.com")
        other = Store.objects.create(organization=self.org, name="Other", slug="other")
        self.configure(store=other)

        one, _ = issue_invoice(first)
        two, _ = issue_invoice(second)
        with mock.patch(
            "backend.apps.invoices.services.timezone.localdate", return_value=date(2099, 1, 2)
        ):
            third_order, _ = self.order(email="cid@example.com")
            three, _ = issue_invoice(third_order)

        year = one.year
        self.assertEqual([one.number, two.number], [f"FA/1/{year}", f"FA/2/{year}"])
        self.assertEqual(three.number, "FA/1/2099")  # a new year starts at 1

    def test_issuing_again_returns_the_same_invoice_and_number(self):
        self.configure()
        order, _ = self.order()

        first = self.panel.post(f"/api/v1/orders/{order.id}/invoice/")
        again = self.panel.post(f"/api/v1/orders/{order.id}/invoice/")

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(first.data["number"], again.data["number"])
        self.assertEqual(Invoice.objects.count(), 1)
        next_order, _ = self.order(email="ben@example.com")
        self.assertTrue(issue_invoice(next_order)[0].number.startswith("FV/2/"))

    def test_failed_issue_does_not_use_a_number(self):
        self.configure()
        unpaid, _ = self.order(paid=False)
        with self.assertRaises(InvoiceError):
            issue_invoice(unpaid)

        paid, _ = self.order(email="ben@example.com")
        self.assertTrue(issue_invoice(paid)[0].number.startswith("FV/1/"))


class AccessTests(InvoiceTestCase):
    def test_unpaid_order_cannot_be_invoiced(self):
        self.configure()
        order, _ = self.order(paid=False)

        response = self.panel.post(f"/api/v1/orders/{order.id}/invoice/")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["detail"], "Only paid orders get an invoice.")

    def test_sales_role_can_read_but_not_issue(self):
        self.configure()
        order, _ = self.order()
        seller = User.objects.create_user(email="sales@example.com", password="x")
        Membership.objects.create(
            organization=self.org, user=seller, role=Membership.Role.SALES, status="active"
        )
        self.panel.force_authenticate(user=seller)

        self.assertEqual(self.panel.post(f"/api/v1/orders/{order.id}/invoice/").status_code, 403)
        issue_invoice(order)
        self.assertEqual(self.panel.get(f"/api/v1/orders/{order.id}/invoice/pdf/").status_code, 200)

    def test_another_organization_cannot_see_or_issue_the_invoice(self):
        self.configure()
        order, _ = self.order()
        issue_invoice(order)
        stranger = User.objects.create_user(email="other@example.com", password="x")
        other_org = Organization.objects.create(name="Other", slug="other-org", status="active")
        Membership.objects.create(
            organization=other_org, user=stranger, role=Membership.Role.OWNER, status="active"
        )
        client = APIClient()
        client.force_authenticate(user=stranger)
        session = client.session
        session["active_organization_id"] = str(other_org.id)
        session.save()

        for method, url in (
            ("get", f"/api/v1/orders/{order.id}/invoice/"),
            ("get", f"/api/v1/orders/{order.id}/invoice/pdf/"),
            ("post", f"/api/v1/orders/{order.id}/invoice/"),
        ):
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(client, method)(url).status_code, 404)

    def test_guest_downloads_with_the_order_token_only(self):
        self.configure()
        order, token = self.order()
        issue_invoice(order)
        guest = Client()
        url = f"{self.base}/orders/{order.id}/invoice/"

        self.assertEqual(guest.get(url, HTTP_X_ORDER_TOKEN=token).status_code, 200)
        self.assertEqual(guest.get(url, HTTP_X_ORDER_TOKEN="wrong").status_code, 404)
        self.assertEqual(guest.get(url).status_code, 404)
        other = Store.objects.create(organization=self.org, name="Other", slug="other")
        self.assertEqual(
            guest.get(
                f"/api/v1/storefront/stores/{other.id}/orders/{order.id}/invoice/",
                HTTP_X_ORDER_TOKEN=token,
            ).status_code,
            404,
        )

    def test_order_shows_its_invoice(self):
        self.configure()
        order, token = self.order()
        invoice, _ = issue_invoice(order)

        panel = self.panel.get(f"/api/v1/orders/{order.id}/").data
        guest = Client().get(f"{self.base}/orders/{order.id}/", HTTP_X_ORDER_TOKEN=token).json()

        self.assertEqual(panel["invoice"]["number"], invoice.number)
        self.assertEqual(guest["invoice"]["number"], invoice.number)

    def test_settings_validate_the_prefix(self):
        url = f"/api/v1/stores/{self.store.id}/invoice-settings/"
        self.assertFalse(self.panel.get(url).data["complete"])

        self.assertEqual(
            self.panel.patch(url, {"number_prefix": "F/V"}, format="json").status_code, 400
        )
        response = self.panel.patch(url, SELLER, format="json")
        self.assertTrue(response.data["complete"])


class CorrectionTests(InvoiceTestCase):
    """The order: mug 100.00 (23 %), book 30.00 (5 %), courier 16.99 (23 %) = 146.99."""

    def refund(self, order, amount, reason="Damaged mug"):
        return request_refund(order, amount=Decimal(amount), reason=reason, actor=self.owner)

    def test_partial_refund_gets_a_correction_by_email(self):
        self.configure()
        order, _ = self.order()
        self.deliver()  # the invoice
        mail.outbox.clear()

        self.refund(order, "50.00")
        self.deliver()

        correction = InvoiceCorrection.objects.get()
        self.assertRegex(correction.number, r"^KOR/1/\d{4}$")
        self.assertEqual(correction.invoice.order, order)
        self.assertEqual(correction.reason, "Damaged mug")
        self.assertEqual(correction.total_gross, Decimal("-50.00"))
        by_rate = {row["rate"]: row for row in correction.rows}
        # Split in proportion to the gross left per rate: 116.99 and 30.00 of 146.99.
        self.assertEqual(by_rate["23.00"]["gross"], "-39.80")
        self.assertEqual(by_rate["5.00"]["gross"], "-10.20")
        self.assertEqual(by_rate["23.00"]["after_gross"], "77.19")
        # The VAT change makes the invoice plus the correction equal the VAT of what is left.
        self.assertEqual(
            Decimal(by_rate["23.00"]["vat"]),
            vat_included(Decimal("77.19"), Decimal("23")) - Decimal("21.88"),
        )
        self.assertEqual(correction.total_net + correction.total_vat, correction.total_gross)
        message = next(m for m in mail.outbox if m.subject.startswith("Faktura korygująca"))
        self.assertEqual(message.to, ["anna@example.com"])
        name, content, _ = message.attachments[0]
        self.assertEqual(name, correction.number.replace("/", "-") + ".pdf")
        self.assertTrue(content.startswith(b"%PDF"))

    def test_refunding_the_rest_corrects_every_rate_to_zero(self):
        self.configure()
        order, _ = self.order()
        invoice, _ = issue_invoice(order)

        self.refund(order, "0.07")
        self.refund(order, "146.92")
        self.deliver()

        first, second = InvoiceCorrection.objects.order_by("sequence")
        self.assertEqual([first.sequence, second.sequence], [1, 2])
        self.assertTrue(all(row["after_gross"] == "0.00" for row in second.rows))
        self.assertEqual(first.total_gross + second.total_gross, -invoice.total_gross)
        self.assertEqual(first.total_vat + second.total_vat, -invoice.total_vat)

    def test_refund_before_the_invoice_is_corrected_when_the_invoice_is_issued(self):
        self.configure()
        order, _ = self.order(invoice=False)
        self.refund(order, "10.00")
        self.deliver()
        self.assertFalse(InvoiceCorrection.objects.exists())

        invoice, _ = issue_invoice(order)

        correction = invoice.corrections.get()
        self.assertEqual(correction.total_gross, Decimal("-10.00"))
        self.assertGreater(correction.created_at, invoice.created_at)

    def test_correcting_again_returns_the_same_correction(self):
        self.configure()
        order, _ = self.order()
        issue_invoice(order)
        refund = self.refund(order, "20.00")

        first = correct_refund(refund)
        again = correct_refund(refund)

        self.assertEqual(first, again)
        self.assertEqual(InvoiceCorrection.objects.count(), 1)

    def test_failed_refund_gets_no_correction(self):
        self.configure()
        order, _ = self.order()
        issue_invoice(order)
        refund = self.refund(order, "20.00")
        Refund.objects.filter(pk=refund.pk).update(status=Refund.Status.FAILED)

        self.assertIsNone(correct_refund(refund))
        self.assertFalse(InvoiceCorrection.objects.exists())

    def test_correction_numbers_have_their_own_series(self):
        self.configure(correction_prefix="FK")
        order, _ = self.order()
        issue_invoice(order)
        self.refund(order, "5.00")
        self.deliver()
        other, _ = self.order(email="ben@example.com")

        self.assertTrue(InvoiceCorrection.objects.get().number.startswith("FK/1/"))
        self.assertTrue(issue_invoice(other)[0].number.startswith("FV/2/"))

    def test_order_lists_the_corrections_and_offers_their_pdf(self):
        self.configure()
        order, token = self.order()
        issue_invoice(order)
        self.refund(order, "5.00")
        self.deliver()
        correction = InvoiceCorrection.objects.get()

        panel = self.panel.get(f"/api/v1/orders/{order.id}/").data
        guest = Client().get(f"{self.base}/orders/{order.id}/", HTTP_X_ORDER_TOKEN=token).json()
        self.assertEqual(panel["invoice"]["corrections"][0]["number"], correction.number)
        self.assertEqual(guest["invoice"]["corrections"][0]["total_gross"], "-5.00")

        pdf = self.panel.get(f"/api/v1/orders/{order.id}/invoice/corrections/{correction.id}/pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        guest_url = f"{self.base}/orders/{order.id}/invoice/corrections/{correction.id}/"
        self.assertEqual(Client().get(guest_url, HTTP_X_ORDER_TOKEN=token).status_code, 200)
        self.assertEqual(Client().get(guest_url, HTTP_X_ORDER_TOKEN="wrong").status_code, 404)

    def test_correction_of_another_order_is_not_found(self):
        self.configure()
        order, _ = self.order()
        issue_invoice(order)
        self.refund(order, "5.00")
        self.deliver()
        other, other_token = self.order(email="ben@example.com")
        correction = InvoiceCorrection.objects.get()

        url = f"/api/v1/orders/{other.id}/invoice/corrections/{correction.id}/pdf/"
        self.assertEqual(self.panel.get(url).status_code, 404)
        guest_url = f"{self.base}/orders/{other.id}/invoice/corrections/{correction.id}/"
        self.assertEqual(Client().get(guest_url, HTTP_X_ORDER_TOKEN=other_token).status_code, 404)

    def test_correction_prefix_must_differ_from_the_invoice_prefix(self):
        url = f"/api/v1/stores/{self.store.id}/invoice-settings/"

        response = self.panel.patch(url, {"correction_prefix": "fv"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("correction_prefix", response.data)
