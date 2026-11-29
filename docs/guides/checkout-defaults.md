# Checkout defaults

> **Not tax or legal advice.** The defaults are sample values for a Polish shop, so the
> template works out of the box. Before real sales, have an accountant and a lawyer
> review the settings, your store terms and your emails for your country.

Each store has its own checkout settings, edited in the panel (Stores → Settings →
Checkout). New stores start with the values from `backend/apps/checkout/config.py`:

| Setting | Default | Notes |
|---|---|---|
| VAT rate | 23 % | The store's rate. Prices are gross; orders store the VAT they include. A product can have its own rate (see below). EU OSS is not implemented. |
| Shipping countries | PL | Checkout refuses other countries. |
| Shipping methods | Courier 16.99, parcel locker 12.99, free from 200.00 | Gross prices in the store currency. |
| Bank transfer | on, 7 days to pay | Recipient and account are placeholders: replace them. Unpaid orders expire after the due date + `BANK_TRANSFER_GRACE_DAYS`. |
| Terms | version `1`, no URL | Set your terms URL; the order stores the accepted version and time. |
| Withdrawal period | 14 days | Shown at checkout and in the confirmation email for physical goods. |
| Invoice | optional, Polish NIP check | EU VAT IDs (VIES) are not validated. |

## VAT rates per product

A product can have its own VAT rate (product → Details → VAT rate). An empty field means
the store's rate; `0` is a rate of 0 %. The order keeps each item's rate and a VAT
breakdown per rate (`tax_breakdown`: gross, net and VAT), so later changes to products or
settings do not change placed orders. The checkout, the order pages and the confirmation
email show the VAT per rate when an order has several.

The calculation (`backend/apps/checkout/tax.py`) makes two assumptions. **Check both with
an accountant for your country:**

- **Shipping** uses the store's rate. In some countries, shipping follows the rate of the
  goods it delivers, or is split between rates.
- **An order discount** is split over the rates in proportion to their gross amounts.

VAT is computed per rate on the sum of that rate's gross amounts, rounded to the cent.
Tax-exempt sales (for example "zw." in Poland) are not the same as a 0 % rate; Kramio does
not mark exemptions yet.

## Consumer rights for digital products

When the cart contains digital products, checkout asks the buyer to request immediate
delivery and to acknowledge losing the right of withdrawal once delivery starts (EU
Consumer Rights Directive, art. 16(m)). The order stores the time of this consent
(`digital_delivery_consent_at`), the confirmation email repeats it, and the order page in
the panel shows it. Check the wording with a lawyer for your market; the texts are in the
`checkout.acceptDigitalDelivery` translation key and in `backend/apps/checkout/handlers.py`.

## Payments

The Core offers bank transfer and, in development only, a simulated online gateway
(`CHECKOUT_FAKE_PAYMENTS`, never in production). Real gateways are payment provider
adapters (see [Extending Kramio](../extensions.md#payment-providers)); Kramio Pro includes
Stripe.
