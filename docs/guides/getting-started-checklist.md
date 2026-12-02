# Getting-started checklist

The overview page shows a **Getting started** card for the store selected in the panel.
It lists six steps and a progress bar. Each step that is not done has a short hint and a
button to the page where the merchant does it.

## Steps

| Step | Done when | Button |
|---|---|---|
| Make the store active | The store status is Active | Store settings → General |
| Add a product buyers can order | An active product has an active variant with a price in the store currency and unreserved stock in a warehouse. Digital products need no stock. | Products |
| Set up a payment method | Checkout offers a provider that takes real money | Store settings → Checkout and payments |
| Set your delivery methods | An active delivery method is not sample data, or it uses a carrier. A store with only digital products skips this step. | Store settings → Delivery methods |
| Add a link to your terms | The checkout settings have a terms URL | Store settings → Checkout and payments |
| Get the first order | The store has an order | Opens the storefront |

Nobody ticks a step by hand: the panel computes every step from the data each time it
shows the card.

## Sample data does not count

A new store gets sample checkout settings (`backend/apps/checkout/config.py`): a bank
account `PL00 0000 ...` and two delivery methods (courier, parcel locker). The checklist
treats them as not done:

- **Payment.** Bank transfer counts only with an account that is not the sample one. The
  test gateway (`CHECKOUT_FAKE_PAYMENTS`) never counts: its provider has
  `test_only = True` (`docs/extensions.md`). An online gateway from a module (for example
  Stripe in Pro) counts when checkout offers it.
- **Delivery.** A method counts when its code, name, price or free-delivery threshold
  differs from the sample, or when it uses a carrier.

## Hiding the card

The card disappears by itself when all six steps are done. An owner or admin can hide it
earlier with **Hide**. This hides it for the whole organization and for every store. The
activity log records the change.

## API

- `GET /api/v1/onboarding/?store_id=<id>` (every member) returns `dismissed`,
  `completed`, `total` and `steps` (`key`, `done`), in the order of the table above.
- `POST /api/v1/onboarding/dismiss/` with `{"dismissed": true}` hides the card;
  `{"dismissed": false}` shows it again (owners and admins).

The rules are in `backend/apps/onboarding/services.py`. The step texts are under
`gettingStarted.steps` in `en.json` and `pl.json`.

The terms step only checks that a link exists. A lawyer must check the text of the terms.
