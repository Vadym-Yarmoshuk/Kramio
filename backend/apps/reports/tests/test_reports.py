"""Sales reports (plan U3.18)."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.checkout.tax import tax_breakdown, total_vat
from backend.apps.orders.models import Customer, Order, OrderItem
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments.models import Payment, Refund
from backend.apps.reports.services import payments_report, periods_report, products_report
from backend.apps.stores.models import Store

D = Decimal
URL = "/api/v1/reports/sales/"
NO_AMOUNT = D("0.00")
FULL_AMOUNT = D("100.00")


class ReportTestCase(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.owner = self.member("owner@example.com", Membership.Role.OWNER)
        self.store = Store.objects.create(
            organization=self.org,
            name="Shop",
            slug="shop",
            status=Store.Status.ACTIVE,
            timezone="Europe/Warsaw",
        )
        self.customer = Customer.objects.create(organization=self.org, email="anna@example.com")
        self.mug = self.variant("Mug", "MUG-1")
        self.book = self.variant("Book", "BOOK-1")

    def member(self, email, role):
        user = User.objects.create_user(email=email)
        Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        return user

    def client_for(self, user):
        client = APIClient()
        client.force_login(user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def variant(self, name, sku):
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name=name,
            slug=sku.lower(),
            status=Product.Status.ACTIVE,
            created_by=self.owner,
        )
        return ProductVariant.objects.create(organization=self.org, product=product, sku=sku)

    def order(
        self,
        placed_at,
        lines,
        *,
        shipping=NO_AMOUNT,
        discount=NO_AMOUNT,
        status=Order.Status.CONFIRMED,
    ):
        """lines: (variant, unit gross price, quantity, VAT rate)."""
        order = Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=self.customer,
            currency="PLN",
            status=status,
            shipping_total=shipping,
            discount_total=discount,
            tax_rate_percent=D("23"),
        )
        for variant, price, quantity, rate in lines:
            OrderItem.objects.create(
                order=order,
                variant=variant,
                product_name=variant.product.name,
                sku=variant.sku,
                quantity=quantity,
                unit_price=price,
                tax_rate_percent=rate,
            )
        breakdown = tax_breakdown(
            ((rate, price * quantity) for _, price, quantity, rate in lines),
            discount=discount,
            shipping=shipping,
            shipping_rate=D("23"),
        )
        Order.objects.filter(pk=order.pk).update(
            created_at=placed_at, tax_breakdown=breakdown, tax_total=total_vat(breakdown)
        )
        return order

    def pay(self, order, provider, *, status=Payment.Status.PAID, amount=FULL_AMOUNT):
        return Payment.objects.create(
            organization=self.org,
            order=order,
            provider=provider,
            status=status,
            amount=amount,
            currency="PLN",
        )

    def refund(self, payment, amount, status=Refund.Status.SUCCEEDED):
        Refund.objects.create(
            organization=self.org,
            payment=payment,
            amount=amount,
            currency="PLN",
            reason="test",
            status=status,
        )


def at(day, hour=12, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


JAN = date(2026, 1, 5)  # a Monday


class PeriodTests(ReportTestCase):
    def test_sales_per_day_follow_the_overview_rules(self):
        # 2 x 123.00 at 23% + 10.00 shipping - 20.00 discount = 236.00 gross.
        self.order(
            at(JAN), [(self.mug, D("123.00"), 2, D("23"))], shipping=D("10"), discount=D("20")
        )
        self.order(at(JAN + timedelta(days=2)), [(self.book, D("105.00"), 1, D("5"))])
        self.order(at(JAN), [(self.mug, D("999.00"), 1, D("23"))], status=Order.Status.DRAFT)
        self.order(at(JAN), [(self.mug, D("999.00"), 1, D("23"))], status=Order.Status.CANCELLED)

        report = periods_report(self.store, JAN, JAN + timedelta(days=3), "day")

        totals = report["totals"]
        self.assertEqual(totals["orders"], 2)
        self.assertEqual(totals["gross"], D("341.00"))
        # VAT: 236.00 at 23% = 44.13; 105.00 at 5% = 5.00.
        self.assertEqual(totals["vat"], D("49.13"))
        self.assertEqual(totals["net"], D("291.87"))
        self.assertEqual(
            [(row["period"], row["orders"], row["gross"]) for row in report["rows"]],
            [
                (JAN, 1, D("236.00")),
                (JAN + timedelta(days=1), 0, D("0.00")),
                (JAN + timedelta(days=2), 1, D("105.00")),
                (JAN + timedelta(days=3), 0, D("0.00")),
            ],
        )

    def test_days_are_the_store_time_zone(self):
        # 23:30 UTC on 5 January is 00:30 on 6 January in Warsaw.
        self.order(at(JAN, 23, 30), [(self.mug, D("10.00"), 1, D("23"))])

        self.assertEqual(periods_report(self.store, JAN, JAN, "day")["totals"]["orders"], 0)
        next_day = periods_report(
            self.store, JAN + timedelta(days=1), JAN + timedelta(days=1), "day"
        )
        self.assertEqual(next_day["totals"]["orders"], 1)

    def test_weeks_start_on_monday_and_months_on_the_first(self):
        self.order(at(JAN + timedelta(days=6)), [(self.mug, D("10.00"), 1, D("23"))])  # Sunday
        self.order(at(JAN + timedelta(days=7)), [(self.mug, D("20.00"), 1, D("23"))])  # Monday

        weeks = periods_report(self.store, JAN + timedelta(days=2), JAN + timedelta(days=8), "week")
        self.assertEqual(
            [(row["period"], row["gross"]) for row in weeks["rows"]],
            [(JAN, D("10.00")), (JAN + timedelta(days=7), D("20.00"))],
        )
        months = periods_report(self.store, date(2025, 12, 20), date(2026, 2, 3), "month")
        self.assertEqual(
            [(row["period"], row["gross"]) for row in months["rows"]],
            [
                (date(2025, 12, 1), D("0.00")),
                (date(2026, 1, 1), D("30.00")),
                (date(2026, 2, 1), D("0.00")),
            ],
        )

    def test_successful_refunds_are_subtracted(self):
        order = self.order(at(JAN), [(self.mug, D("100.00"), 1, D("23"))])
        payment = self.pay(order, "bank_transfer")
        self.refund(payment, D("30.00"))
        self.refund(payment, D("50.00"), status=Refund.Status.PENDING)

        totals = periods_report(self.store, JAN, JAN, "day")["totals"]

        self.assertEqual((totals["refunds"], totals["after_refunds"]), (D("30.00"), D("70.00")))


class PaymentAndProductTests(ReportTestCase):
    def test_sales_per_payment_provider(self):
        paid = self.order(at(JAN), [(self.mug, D("100.00"), 1, D("23"))])
        self.pay(paid, "bank_transfer")
        # A later attempt that failed does not move the paid order to another provider.
        late = self.pay(paid, "fake_online", status=Payment.Status.FAILED)
        Payment.objects.filter(pk=late.pk).update(created_at=timezone.now() + timedelta(hours=1))
        failed = self.order(at(JAN), [(self.mug, D("40.00"), 1, D("23"))])
        self.pay(failed, "fake_online", status=Payment.Status.FAILED)
        self.order(at(JAN), [(self.book, D("10.00"), 1, D("5"))])  # panel order, no payment

        rows = payments_report(self.store, JAN, JAN)["rows"]

        self.assertEqual(
            [(row["provider"], row["orders"], row["gross"]) for row in rows],
            [
                ("bank_transfer", 1, D("100.00")),
                ("fake_online", 1, D("40.00")),
                ("", 1, D("10.00")),
            ],
        )
        self.assertEqual(rows[0]["name"], "Bank transfer")
        self.assertEqual(rows[2]["name"], "")

    def test_sales_per_variant_before_order_discounts(self):
        self.order(
            at(JAN),
            [(self.mug, D("123.00"), 2, D("23")), (self.book, D("105.00"), 1, D("5"))],
            discount=D("50.00"),
            shipping=D("15.00"),
        )
        self.order(at(JAN), [(self.mug, D("123.00"), 1, D("8"))])

        report = products_report(self.store, JAN, JAN)

        mug, book = report["rows"]
        self.assertEqual((mug["sku"], mug["quantity"], mug["gross"]), ("MUG-1", 3, D("369.00")))
        # 246.00 at 23% (46.00) + 123.00 at 8% (9.11).
        self.assertEqual((mug["vat"], mug["net"]), (D("55.11"), D("313.89")))
        self.assertEqual((book["vat"], book["gross"]), (D("5.00"), D("105.00")))
        self.assertEqual(report["totals"]["quantity"], 4)
        self.assertEqual(report["totals"]["gross"], D("474.00"))


class ApiTests(ReportTestCase):
    def params(self, **extra):
        return {"store_id": str(self.store.id), **extra}

    def test_report_roles(self):
        accountant = self.member("books@example.com", Membership.Role.ACCOUNTANT)
        seller = self.member("seller@example.com", Membership.Role.SALES)

        for path in ("periods/", "products/", "payments/"):
            self.assertEqual(
                self.client_for(accountant).get(URL + path, self.params()).status_code, 200
            )
            self.assertEqual(
                self.client_for(seller).get(URL + path, self.params()).status_code, 403
            )

    def test_the_default_range_is_the_last_30_days(self):
        body = self.client_for(self.owner).get(URL + "periods/", self.params()).json()

        today = timezone.localtime(timezone=ZoneInfo(self.store.timezone)).date()
        self.assertEqual(body["created_to"], today.isoformat())
        self.assertEqual(body["created_from"], (today - timedelta(days=29)).isoformat())
        self.assertEqual((body["group"], body["currency"], len(body["rows"])), ("day", "PLN", 30))

    def test_invalid_ranges_and_stores(self):
        client = self.client_for(self.owner)
        other = Organization.objects.create(name="Other", slug="other", status="active")
        foreign = Store.objects.create(organization=other, name="B", slug="b")

        backwards = self.params(created_from="2026-02-01", created_to="2026-01-01")
        too_long = self.params(created_from="2025-01-01", created_to="2026-01-02")
        self.assertEqual(client.get(URL + "periods/", backwards).status_code, 400)
        self.assertEqual(client.get(URL + "periods/", too_long).status_code, 400)
        one_year = self.params(created_from="2025-01-01", created_to="2026-01-01")
        self.assertEqual(client.get(URL + "periods/", one_year).status_code, 200)
        self.assertEqual(client.get(URL + "periods/", self.params(group="year")).status_code, 400)
        self.assertEqual(
            client.get(URL + "products/", {"store_id": str(foreign.id)}).status_code, 404
        )

    def test_csv_export(self):
        self.order(at(JAN), [(self.mug, D("123.00"), 2, D("23"))])
        client = self.client_for(self.owner)
        params = self.params(created_from=JAN.isoformat(), created_to=JAN.isoformat())

        response = client.get(
            URL + "export/", {**params, "report": "products", "delimiter": "semicolon"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("sales-products-shop-20260105-20260105.csv", response["Content-Disposition"])
        lines = b"".join(response.streaming_content).decode("utf-8-sig").splitlines()
        self.assertEqual(lines[0], "sku;product_name;quantity;net;vat;gross;currency")
        self.assertEqual(lines[1], "MUG-1;Mug;2;200,00;46,00;246,00;PLN")
        self.assertEqual(client.get(URL + "export/", params).status_code, 400)


class PanelOrderVatTests(ReportTestCase):
    def test_a_panel_order_records_vat_like_checkout(self):
        Price.objects.create(
            organization=self.org, variant=self.mug, amount=D("123.00"), currency="PLN"
        )
        Price.objects.create(
            organization=self.org, variant=self.book, amount=D("105.00"), currency="PLN"
        )
        Product.objects.filter(pk=self.book.product_id).update(vat_rate_percent=D("5"))

        response = self.client_for(self.owner).post(
            "/api/v1/orders/",
            {
                "store_id": str(self.store.id),
                "customer": {"email": "anna@example.com"},
                "items": [
                    {"variant_id": str(self.mug.id), "quantity": 2},
                    {"variant_id": str(self.book.id), "quantity": 1},
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.content)
        order = Order.objects.get(pk=response.json()["id"])
        self.assertEqual(
            order.tax_breakdown,
            [
                {"rate": "23.00", "gross": "246.00", "net": "200.00", "vat": "46.00"},
                {"rate": "5.00", "gross": "105.00", "net": "100.00", "vat": "5.00"},
            ],
        )
        self.assertEqual(order.tax_total, D("51.00"))
        rates = sorted(order.items.values_list("tax_rate_percent", flat=True))
        self.assertEqual(rates, [D("5"), D("23")])
