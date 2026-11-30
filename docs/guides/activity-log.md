# Activity log

The activity log shows who changed what in an organization, and when. Use it to answer
"who changed this price?" or "which key created these orders?", and for support.

## Read it

Panel → Organization → **Activity** (owners and admins). Each entry has:

- the date, the person (email) or the API key (`API key: <name>`);
- the action: created, changed or deleted;
- the object: its type (`catalog.product`), name and ID;
- the changed fields with the old and the new value.

Filter by type and action, or search for a person, a key, an object name or an ID. The
API is `GET /api/v1/activity/` (paginated; `object_type`, `object_id`, `action`, `search`,
`created_from`, `created_to`) and `GET /api/v1/activity/object-types/`.

## What is recorded

- Every create, update and delete of the organization's data (models with an
  `organization` field) during a **write request to the panel API** (`POST`, `PUT`,
  `PATCH`, `DELETE` on `/api/v1/`) by a **signed-in user or an API key**.
- Side effects of the same request too (for example the stock items that an order
  change moves).
- Only the fields that really changed. A save without a change adds no entry.

Not recorded:

- the storefront (buyers), provider webhooks and background jobs: they are not panel
  changes;
- reads (`GET`), also of personal data. CSV exports are in **Import and export history**;
- `QuerySet.update()` and bulk operations, which send no model signals;
- logs of their own: stock movements, outbox events, webhook deliveries, CSV transfers.

## Privacy and security

- Fields whose name contains `secret`, `token`, `password` or `hash` show `***`. Long
  values are shortened.
- Entries can hold personal data (for example a changed customer email). They are kept
  for **365 days** (`ACTIVITY_RETENTION_DAYS`); the nightly task `activity.purge` deletes
  older ones.
- The entry is saved in the same transaction as the change. A change that is rolled back
  (a CSV check, an error) leaves no entry.
- Each entry has the request ID, so you can find the same request in the logs.

## How it works

`ActivityMiddleware` marks a panel write request. Model signals (`post_init`,
`post_save`, `post_delete`) compare the fields before and after the save and write an
`ActivityEntry`. Code: `backend/apps/activity/capture.py`. A model in an extension is
recorded automatically when it has an `organization` field.
