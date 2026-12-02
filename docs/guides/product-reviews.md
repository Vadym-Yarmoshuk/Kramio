# Product reviews

Buyers rate and review products they bought. The store checks every review before the
storefront shows it.

## Who can write a review

- A buyer signed in with a buyer account (`BUYER_ACCOUNTS_ENABLED`).
- The buyer has a **shipped or completed** order of the product in this store, linked to
  the account. Guest orders do not count.
- One review per product and buyer. A rejected review can be changed and sent again.

So every review is a verified purchase. The storefront marks it "Verified purchase".

A review has a rating from 1 to 5, a title (up to 120 characters) and a text (up to 2000).
The storefront shows the buyer's first name and the initial of the last name ("Ewa K."),
or "Customer" when the account has no name.

## Moderation

1. A new review is **waiting for approval**. Members with the catalog role (owners,
   admins, managers) get a notification.
2. In **Catalog → Reviews** they **publish** it or **reject** it with a reason. The buyer
   sees the reason under the product and can send a changed review.
3. They can **answer** a review. The answer is public, under the review. An empty answer
   removes it.

Moderation and answers are in the activity log. Other members can read the list.

## In the storefront

- The product page shows the average, the number of reviews, the published reviews
  (newest first, 10 per page) and the signed-in buyer's own review or the form.
- Product cards show the stars and the number of reviews.
- The product page's structured data has an `AggregateRating` for search engines.

Only published reviews count. The product data is cached (plan U2.8); publishing,
rejecting or answering a review clears the cache of the organization.

## Personal data

- The buyer's data export (account page) lists their reviews in the store.
- Deleting the buyer account deletes its reviews.

**To check with a lawyer:** the EU Omnibus directive (in Poland, the act on combating
unfair commercial practices) requires a store to say whether and how it checks that
reviews come from buyers. Kramio accepts reviews only from buyers with a received order;
put that information in the store's terms or on the product page.

## API

| Endpoint | Who |
|---|---|
| `GET /api/v1/storefront/stores/<store>/products/<product>/reviews/?page=` | anyone; `viewer` part for the signed-in buyer |
| `POST` the same URL with `rating`, `title`, `body` | signed-in buyer who received the product |
| `GET /api/v1/reviews/?status=&store_id=` | members |
| `POST /api/v1/reviews/<id>/moderate/` (`action`: `approve` or `reject`, `reason`) | owners, admins, managers |
| `PATCH /api/v1/reviews/<id>/reply/` (`reply`) | owners, admins, managers |

Storefront product data has `rating`: `{"average": "4.5", "count": 12}` (`average` is
null without reviews). The rules are in `backend/apps/reviews/services.py`.
