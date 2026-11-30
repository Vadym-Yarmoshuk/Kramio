# Privacy (GDPR) tools

Kramio helps a merchant answer a customer's requests about personal data and keep data
only as long as needed. These tools support the merchant's duties as a data controller;
they are not legal advice. **Check the retention periods and your process with a data
protection specialist and an accountant.**

## Export a customer's data

Panel → Customers → a customer → **Export data** (owners and admins). The JSON file has
what this organization keeps about the customer:

- contact data and saved addresses;
- orders with items, amounts, address snapshots, tax ID, delivery method, accepted terms;
- invoices (number, date, buyer data, total), shipments (carrier, status, tracking);
- digital downloads (date, IP network, browser);
- addresses saved at checkout by the buyer account that placed the orders.

Each export is recorded in the activity log ("Personal data exported").

API: `GET /api/v1/privacy/customers/<id>/export/`.

## Erase a customer's data

Panel → the customer → **Erase personal data**, then type the customer's email to
confirm. Kramio then, in this organization:

- replaces the name, email and phone with placeholders and marks the customer as
  anonymized;
- deletes the customer's addresses and the checkout addresses of the linked buyer
  account;
- keeps only the country in the address snapshots of the orders; clears the tax ID and
  the link to the buyer account;
- clears the IP network and browser of digital downloads;
- removes the customer from the payloads of past webhook deliveries;
- clears the activity log entries about the customer, its addresses and its orders, and
  writes one entry "Personal data erased" without the data.

What stays:

- **orders** with their amounts and items (sales figures, stock history);
- **invoices and correction invoices**, unchanged: tax law requires keeping them (in
  Poland usually 5 years from the end of the tax year; verify the period for your
  case).

Customers with open orders (draft, confirmed, processing, shipped) cannot be erased yet:
complete or cancel the orders first. If the same person orders again, Kramio creates a
new customer.

API: `POST /api/v1/privacy/customers/<id>/anonymize/` with `{"confirm_email": "..."}`.

## Retention

Panel → Organization → **Privacy** (owners and admins):

- **Erase inactive customers:** never (the default) or after 12, 24, 36, 60 or 120
  months without an order. The nightly task `privacy.apply_retention` erases them the
  same way (customers with open orders are skipped).

Fixed periods for all organizations:

| Data | Kept | Setting |
|---|---|---|
| Activity log | 365 days | `ACTIVITY_RETENTION_DAYS` |
| Webhook deliveries | 30 days | `WEBHOOK_DELIVERY_RETENTION_DAYS` |
| IP network and browser of digital downloads | 90 days | `DOWNLOAD_DETAILS_RETENTION_DAYS` |
| Outbox events | 30 days | `OUTBOX_RETENTION_DAYS` |
| Guest carts | see `carts.purge` | — |
| Invoices | not deleted | tax law |

## The buyer's own requests

Buyers with an account download their data and delete the account themselves in the
storefront ([buyer-accounts.md](buyer-accounts.md#the-buyers-own-data)). Orders stay with
the stores; a store erases its customer data here.

## Not covered yet

- Backups keep copies until they expire (the backup service in Kramio Pro); an erasure
  does not change existing backups.
- Emails already sent and data in external systems (payment providers, carriers, your
  webhook receivers) are outside Kramio.
