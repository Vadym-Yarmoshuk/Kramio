# Checkout defaults

> **Not tax or legal advice.** The defaults are sample values for a Polish shop, so the
> template works out of the box. Before real sales, have an accountant and a lawyer
> review the settings, your store terms and your emails for your country.

Each store has its own checkout settings, edited in the panel (Stores → Settings →
Checkout). New stores start with the values from `backend/apps/checkout/config.py`:

| Setting | Default | Notes |
|---|---|---|
| VAT rate | 23 % | Prices are gross; orders store the VAT they include. One rate per store; per-product rates and EU OSS are not implemented. |
| Shipping countries | PL | Checkout refuses other countries. |
| Shipping methods | Courier 16.99, parcel locker 12.99, free from 200.00 | Gross prices in the store currency. |
| Bank transfer | on, 7 days to pay | Recipient and account are placeholders: replace them. Unpaid orders expire after the due date + `BANK_TRANSFER_GRACE_DAYS`. |
| Terms | version `1`, no URL | Set your terms URL; the order stores the accepted version and time. |
| Withdrawal period | 14 days | Shown at checkout and in the confirmation email for physical goods. |
| Invoice | optional, Polish NIP check | EU VAT IDs (VIES) are not validated. |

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
