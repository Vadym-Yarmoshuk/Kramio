# Emails

Kramio sends every email as HTML with a plain-text part. Email clients that do not show
HTML show the text part, which has the same content.

## Buyer emails

Buyer emails come from the store. Each one shows:

- the store's logo (or its name), and its colour on the top bar and on the buttons;
- the text in the store's language: Polish for a `pl-*` locale (Stores → Settings →
  General → Locale), English otherwise;
- the store's name as the sender's name, with the address from `DEFAULT_FROM_EMAIL`;
- a footer with the store's name, a link to the storefront and the seller from the
  invoice settings (name, address, tax ID), when they are filled in.

| Email | When |
|---|---|
| Order received | The order is placed. Lines, total, VAT, bank transfer data, a link to the order page, the withdrawal note. |
| Payment received | A storefront order is paid. |
| Order shipped | The order status changes to shipped. A button for each tracking link. |
| Ready for pickup | The parcel waits at the pickup point. |
| Order cancelled | An unpaid order expires. |
| Refund | A payment is refunded. |
| Your downloads | Digital files are ready. |
| Invoice, correction invoice | An invoice or a correction is issued (the PDF is attached). |

The button text is black or white, whichever has more contrast on the store colour. The
layout uses tables and inline styles, so common email clients show it the same way. In
dark mode, clients that support `prefers-color-scheme` show dark backgrounds.

## Preview

Stores → Settings → **Emails** shows the order confirmation with a sample order: the
store's currency, VAT rate, bank transfer data, return period and seller. You can switch
between the light and the dark version. The preview sends nothing. Every member can open
it.

## Merchant emails

Invitations and the "webhook endpoint switched off" alert come from the product. They use
`APP_NAME` (Compose passes `VITE_APP_NAME`) and `PANEL_EMAIL_LANGUAGE` (`en` by default,
or `pl`).

## Change the texts or add a language

- Texts: `backend/apps/emails/texts.py`. Each language is a dictionary with the same
  keys. A test fails when a key or a `{placeholder}` is missing in one language.
- To add a language, add a dictionary and extend `language_of()`.
- Layout: `backend/apps/emails/templates/emails/message.html`.
- A handler builds an email from blocks (`Paragraph`, `Note`, `Lines`, `Details`,
  `Button`) and calls `send()` (`backend/apps/emails/message.py`). The same blocks become
  the HTML and the text part.

## Safety

- The template escapes every value, so store names, product names and addresses never
  become HTML.
- A button links only to `http` or `https` addresses. Other links, for example from a
  carrier's tracking data, appear as text.
- The store colour must be `#RRGGBB`. Other values use the default colour.
- The panel preview shows the HTML in a sandboxed frame (no scripts, no forms).

The texts about the right of withdrawal and digital products are examples. Have a lawyer
check them for your shop and country.
