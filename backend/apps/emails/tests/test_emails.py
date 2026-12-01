"""HTML emails with store branding in the store's language (plan U2.15)."""

import re
import string
from decimal import Decimal

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.checkout.emails import OrderSummary, order_placed
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.emails import message as email
from backend.apps.emails.texts import TEXTS, language_of, money
from backend.apps.invoices.models import InvoiceSettings
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


def placeholders(template):
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


class TextTests(TestCase):
    def test_every_language_has_the_same_keys_and_placeholders(self):
        english = TEXTS["en"]
        for language, texts in TEXTS.items():
            with self.subTest(language=language):
                self.assertEqual(set(texts), set(english))
                for key, template in texts.items():
                    self.assertEqual(placeholders(template), placeholders(english[key]), key)

    def test_the_store_locale_picks_the_language(self):
        for locale, language in (
            ("pl-PL", "pl"),
            ("pl", "pl"),
            ("en-GB", "en"),
            ("de-DE", "en"),
            ("", "en"),
        ):
            with self.subTest(locale=locale):
                self.assertEqual(language_of(locale), language)

    def test_amounts_follow_the_language(self):
        self.assertEqual(money(Decimal("1234.5"), "PLN", "en"), "1234.50 PLN")
        self.assertEqual(money(Decimal("1234.5"), "PLN", "pl"), "1 234,50 PLN")
        self.assertEqual(money(Decimal("9.9"), "EUR", "pl"), "9,90 EUR")


@override_settings(
    STOREFRONT_BASE_URL="https://shop.example.com",
    DEFAULT_FROM_EMAIL="Kramio <no-reply@example.com>",
)
class StoreEmailTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.store = Store.objects.create(
            organization=self.org,
            name="Kawa <script>alert(1)</script>",
            slug="kawa",
            status=Store.Status.ACTIVE,
            primary_color="#ffd400",
            logo_storage_key="logos/kawa.png",
            logo_updated_at=timezone.now(),
        )
        InvoiceSettings.objects.create(
            store=self.store,
            seller_name="Kawa sp. z o.o.",
            seller_address="ul. Prosta 1\n00-001 Warszawa",
            seller_tax_id="5260250274",
        )

    def summary(self, **extra):
        values = {
            "number": "2026/000001",
            "store_name": email.single_line(self.store.name),
            "currency": "PLN",
            "lines": [("Mug <b>big</b>", "MUG-1", 2, Decimal("59.98"))],
            "grand_total": Decimal("71.98"),
            "tax_total": Decimal("13.46"),
            "tax_rows": [(Decimal("23.00"), Decimal("13.46"))],
            "withdrawal_days": 14,
            "physical": True,
            "shipping": ("Kurier", Decimal("12.00")),
            "order_url": "https://shop.example.com/store/x/order/y#token=z",
        }
        return OrderSummary(**{**values, **extra})

    def send_confirmation(self, **extra):
        brand = email.store_brand(self.store)
        subject, blocks = order_placed(brand, self.summary(**extra))
        email.send(brand, to=["anna@example.com"], subject=subject, blocks=blocks)
        return mail.outbox[-1]

    def test_the_buyer_gets_html_and_text_with_the_stores_brand_in_polish(self):
        message = self.send_confirmation()

        html, mimetype = message.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        self.assertEqual(message.subject, "Otrzymaliśmy zamówienie 2026/000001")
        self.assertIn("Zobacz zamówienie", html)
        self.assertIn("#ffd400", html)  # the store colour
        self.assertIn('lang="pl"', html)
        logo = re.search(r'<img src="([^"]+)"', html).group(1)
        self.assertTrue(
            logo.startswith(
                f"https://shop.example.com/api/v1/storefront/stores/{self.store.id}/logo/"
            )
        )
        # The seller from the invoice settings, in both parts.
        for part in (html, message.body):
            self.assertIn("Kawa sp. z o.o.", part)
            self.assertIn("ul. Prosta 1, 00-001 Warszawa", part)
            self.assertIn("NIP: 5260250274", part)
        self.assertIn("- Mug <b>big</b> (MUG-1) × 2: 59,98 PLN", message.body)
        self.assertIn("Razem: 71,98 PLN (w tym VAT 23%: 13,46 PLN)", message.body)

    def test_names_never_become_markup(self):
        html = self.send_confirmation().alternatives[0][0]

        self.assertNotIn("<script>", html)
        self.assertNotIn("<b>big</b>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_the_sender_name_is_the_store(self):
        message = self.send_confirmation()

        self.assertIn("no-reply@example.com", message.from_email)
        self.assertIn("Kawa", message.from_email)
        self.assertNotIn("Kramio", message.from_email)

    def test_an_english_store_writes_in_english(self):
        Store.objects.filter(pk=self.store.pk).update(default_locale="en-GB")
        self.store.refresh_from_db()

        message = self.send_confirmation()

        self.assertEqual(message.subject, "Order 2026/000001 received")
        self.assertIn("Tax ID: 5260250274", message.body)
        self.assertIn("Total: 71.98 PLN (includes 23% VAT: 13.46 PLN)", message.body)

    def test_the_button_text_has_contrast_on_the_store_colour(self):
        for color, on_color in (
            ("#ffd400", "#000000"),
            ("#0b3d91", "#ffffff"),
            ("#111111", "#ffffff"),
        ):
            with self.subTest(color=color):
                self.assertEqual(
                    email.Brand(name="x", language="en", color=color).on_color, on_color
                )

    def test_a_bad_colour_falls_back_to_the_default(self):
        Store.objects.filter(pk=self.store.pk).update(primary_color="red;x:")
        self.store.refresh_from_db()

        self.assertEqual(email.store_brand(self.store).color, email.DEFAULT_COLOR)

    def test_only_web_links_become_buttons(self):
        brand = email.store_brand(self.store)
        email.send(
            brand,
            to=["anna@example.com"],
            subject="x",
            blocks=[email.Button("Track", "javascript:alert(1)")],
        )

        html = mail.outbox[-1].alternatives[0][0]
        self.assertNotIn('href="javascript:', html)
        self.assertIn("Track: javascript:alert(1)", mail.outbox[-1].body)

    def test_attachments_and_a_one_line_subject(self):
        brand = email.store_brand(self.store)
        email.send(
            brand,
            to=["anna@example.com"],
            subject="Faktura\nFV/1",
            blocks=[email.Paragraph("x")],
            attachments=[("FV-1.pdf", b"%PDF-1.4", "application/pdf")],
        )

        message = mail.outbox[-1]
        self.assertEqual(message.subject, "Faktura FV/1")
        self.assertEqual(message.attachments[0][0], "FV-1.pdf")

    def test_without_seller_data_or_logo_the_store_name_stands_alone(self):
        InvoiceSettings.objects.all().delete()
        Store.objects.filter(pk=self.store.pk).update(logo_storage_key="", name="Kawa")
        self.store.refresh_from_db()

        message = self.send_confirmation()

        html = message.alternatives[0][0]
        self.assertNotIn("<img", html)
        self.assertNotIn("NIP", message.body)


@override_settings(APP_NAME="Sklepik", DEFAULT_FROM_EMAIL="no-reply@example.com")
class PlatformEmailTests(TestCase):
    def test_merchant_emails_use_the_product_name_and_the_panel_language(self):
        brand = email.platform_brand()
        self.assertEqual((brand.name, brand.language), ("Sklepik", "en"))
        with override_settings(PANEL_EMAIL_LANGUAGE="pl"):
            self.assertEqual(email.platform_brand().language, "pl")

        email.send(brand, to=["owner@example.com"], subject="Hi", blocks=[email.Paragraph("x")])

        self.assertEqual(mail.outbox[0].from_email, "Sklepik <no-reply@example.com>")


@override_settings(STOREFRONT_BASE_URL="https://shop.example.com")
class PreviewTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=self.org, user=self.owner, role=Membership.Role.VIEWER, status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Kawa", slug="kawa", status=Store.Status.ACTIVE
        )
        self.client = APIClient()
        self.client.force_login(self.owner)
        session = self.client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def preview(self):
        response = self.client.get(f"/api/v1/stores/{self.store.id}/email-preview/")
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_every_member_previews_the_confirmation_without_sending_it(self):
        data = self.preview()

        self.assertEqual(data["subject"], "Otrzymaliśmy zamówienie 2026/000123")
        self.assertIn("Przykładowy produkt A", data["html"])
        self.assertIn("Razem:", data["text"])
        self.assertEqual(mail.outbox, [])

    def test_the_preview_shows_the_stores_bank_transfer_settings(self):
        row = checkout_settings(self.store)
        row.bank_transfer_enabled = True
        row.bank_recipient = "Kawa sp. z o.o."
        row.bank_account = "PL00 1111 2222"
        row.save()

        data = self.preview()

        self.assertIn("PL00 1111 2222", data["text"])
        self.assertIn("Prosimy o przelew", data["html"])
