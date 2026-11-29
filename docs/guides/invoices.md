# Invoices

> **Not tax or legal advice.** Have an accountant check the invoice content, the numbering
> and your obligations before real sales. In Poland, invoices between businesses may have
> to go through KSeF (the national e-invoicing system); Kramio Core makes PDF invoices
> only. KSeF is planned as a Pro module.

## Set up the seller

Panel → Stores → a store → **Invoices**:

- seller (company name), address and tax ID (NIP): required; without them no invoice is
  issued, not even automatically;
- place of issue, number prefix (`FV` by default), correction prefix (`KOR` by default;
  it must differ from the number prefix) and an optional footer.

The bank account comes from the checkout settings (bank transfer).

## When invoices are issued

- **Automatically** after the payment, when the buyer ticked "I need a VAT invoice" at
  checkout (`order.paid` event, worker).
- **By hand** in the panel: Orders → an order → Invoice → **Issue invoice**, for any paid
  order (roles with the "record payments" capability: owner, admin, manager, accountant).

An order has at most one invoice. Issuing again returns the same invoice.

The buyer gets the PDF by email and can download it from the order status page. The panel
shows the number on the order and offers the PDF.

## Numbers

Numbers run per store and per year: `FV/1/2026`, `FV/2/2026`, … and start again at 1 in
a new year. A number is given out in the same database transaction as the invoice, under
a lock, so there are no gaps and no duplicates (a failed issue uses no number).

Correction invoices have their own series with the same rules: `KOR/1/2026`, `KOR/2/2026`, …

## Content

The invoice is a snapshot taken when it is issued: seller, buyer (company or name, address,
tax ID), lines, VAT per rate and totals. Later changes to the store, the products or the
order do not change it, and its PDF is the same on every download.

- Lines: the products with their unit gross price and VAT rate, the discount per VAT rate
  (if a discount code was used) and the delivery.
- VAT per rate: net, VAT and gross, computed from the gross amounts per rate (see
  [checkout defaults](checkout-defaults.md#vat-rates-per-product) for the assumptions).
- Date of sale: the date of the payment.
- Language: Polish for stores with a `pl-*` locale, English otherwise.

PDFs use the DejaVu Sans font (`fonts-dejavu-core` in the backend image). Outside Docker,
install that package or set `INVOICE_FONT_DIR` to a folder with `DejaVuSans.ttf` and
`DejaVuSans-Bold.ttf`.

## Correction invoices

Every refund that succeeds on an order with an invoice gets a correction invoice
(`payment.refunded` event, worker). Nothing to click: the refund form says so.

- **One correction per refund.** A refund made before the invoice was issued is corrected
  right after the invoice, in the same transaction.
- **Split over VAT rates.** Refunds in Kramio are amounts, not items. The correction splits
  the amount over the VAT rates in proportion to the gross amount still left at each rate
  (the same rule as for discounts). A refund of everything that is left takes every rate
  to zero exactly.
- **VAT of the change** is the VAT after the correction minus the VAT before it. So the
  invoice and all its corrections always add up to the VAT of what is left.
- **Content:** number, issue date, the corrected invoice (number and date), the date of
  sale, the reason (from the refund), seller and buyer (from the invoice), the items of
  the corrected invoice and, per VAT rate, the gross before, the change (net, VAT, gross)
  and the gross after.
- **Access:** the buyer gets the PDF by email and can download it from the order status
  page. In the panel, the invoice card on the order lists the corrections with their PDFs.

> **Check with an accountant:** a correction that is split over rates instead of naming
> the returned items, and corrections for refunds made before the invoice. In Poland,
> a lower VAT after a correction may need documents that confirm the terms agreed with
> the buyer.

## Not yet

- Corrections of single items (refunds would need lines), corrections for reasons other
  than a refund (for example a wrong address), and corrections of invoices issued before
  this version for refunds made before it.
- KSeF, invoices for orders created in the panel, VAT exemptions ("zw."), foreign
  currencies with exchange rates, split payment (MPP) notes.
