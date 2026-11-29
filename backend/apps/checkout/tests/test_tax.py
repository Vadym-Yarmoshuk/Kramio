from decimal import Decimal

from django.test import SimpleTestCase

from backend.apps.checkout.tax import split_discount, tax_breakdown, total_vat

D = Decimal


class TaxBreakdownTests(SimpleTestCase):
    def test_discount_is_split_in_proportion_and_adds_up(self):
        shares = split_discount({D("23"): D("100.00"), D("5"): D("30.00")}, D("13.00"))
        self.assertEqual(shares, {D("23"): D("10.00"), D("5"): D("3.00")})

        # Rounding goes to the largest group, so the shares add up to the discount.
        shares = split_discount(
            {D("23"): D("10.00"), D("8"): D("10.00"), D("5"): D("10.01")}, D("10.00")
        )
        self.assertEqual(sum(shares.values()), D("10.00"))
        self.assertEqual(shares[D("5")], D("3.34"))

    def test_rates_with_discount_and_shipping(self):
        rows = tax_breakdown(
            [(D("23"), D("100.00")), (D("5"), D("30.00"))],
            discount=D("13.00"),
            shipping=D("16.99"),
            shipping_rate=D("23"),
        )

        self.assertEqual(
            rows,
            [
                {"rate": "23.00", "gross": "106.99", "net": "86.98", "vat": "20.01"},
                {"rate": "5.00", "gross": "27.00", "net": "25.71", "vat": "1.29"},
            ],
        )
        self.assertEqual(total_vat(rows), D("21.30"))

    def test_same_rate_lines_are_summed_and_empty_rates_left_out(self):
        rows = tax_breakdown(
            [(D("23"), D("10.00")), (D("23"), D("20.00")), (D("0"), D("0.00"))],
            shipping_rate=D("23"),
        )

        self.assertEqual(rows, [{"rate": "23.00", "gross": "30.00", "net": "24.39", "vat": "5.61"}])

    def test_full_discount_leaves_only_shipping(self):
        rows = tax_breakdown(
            [(D("5"), D("30.00"))], discount=D("30.00"), shipping=D("10.00"), shipping_rate=D("23")
        )

        self.assertEqual([row["rate"] for row in rows], ["23.00"])
