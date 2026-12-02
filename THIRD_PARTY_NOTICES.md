# Third-party notices

This project includes source code adapted from third-party projects. Their licenses
require the notices below to stay with the code.

## Material UI templates (MIT)

Source: <https://github.com/mui/material-ui/tree/v9.5.0/docs/data/material/getting-started/templates>
(tag `v9.5.0`). Files adapted from these templates carry a comment at the top that names
the template. They live mainly in:

- `frontend/src/theme/components/` — component customizations (structure and sizes; the
  colours are Kramio's own White and Black themes)
- `frontend/src/theme/primitives.ts`, `ColorModeMenu.tsx`, `layout.tsx` (`FloatingToolbar`)
- `frontend/src/layout/dashboard/` — CRUD dashboard layout, header, sidebar, page container
- `frontend/src/hooks/useDialogs/`, `frontend/src/hooks/useNotifications/`
- `frontend/src/components/StatCard.tsx` — Dashboard template
- `frontend/src/auth/SignInPage.tsx` — Sign-in template (styles)
- `frontend/src/storefront/StorefrontLayout.tsx`, `StorefrontHome.tsx` — Marketing page template (styles)
- `frontend/src/storefront/CheckoutPage.tsx` — Checkout template (layout)

Only the MIT-licensed packages are used (`@mui/material`, `@mui/x-data-grid`,
`@mui/x-charts`). No MUI X Pro or Premium package is required.

```
MIT License

Copyright (c) 2014 Call-Em-All

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Inter font (SIL Open Font License 1.1)

The Inter typeface by Rasmus Andersson is bundled through the `@fontsource/inter` npm
package (served from the application, not from Google). License:
<https://github.com/rsms/inter/blob/master/LICENSE.txt>. The OFL allows bundling the font
with software, also commercially; the font itself may not be sold on its own.

## Dependencies

npm and Python dependencies keep their own licenses inside their packages
(`frontend/node_modules`, `uv.lock`). Docker images keep the licenses of their
publishers. Valkey (BSD-3-Clause) is used instead of Redis 8 (AGPL/RSAL/SSPL).

### License review (2026-11-23)

Read from the installed packages' metadata. Everything is permissive (MIT, ISC, BSD,
Apache-2.0, PSF) except the items below, which are compatible with the MIT Core and with
commercial distribution when used as unmodified dependencies:

| Package | License | Note |
|---|---|---|
| `psycopg`, `psycopg-binary` (backend) | LGPL-3.0-only | Imported as a separate, replaceable library (installed by pip/uv). If you ship a modified psycopg, publish those changes under the LGPL. |
| `mozilla-django-oidc` (backend), `certifi` (backend) | MPL-2.0 | File-level copyleft: changes to their files must stay under the MPL; your own code is not affected. |
| `pathspec` (development tools only) | MPL-2.0 | Not part of the production image. |
| `axe-core`, `@axe-core/playwright` (end-to-end tests only) | MPL-2.0 | Test tools; not part of the production build. Added with plan U3.20. |
| Frontend runtime bundle (129 packages) | MIT, ISC, BSD-3-Clause, Apache-2.0 | No copyleft licenses. |

Docker images used by Compose: PostgreSQL (PostgreSQL License), Keycloak (Apache-2.0),
RabbitMQ (MPL-2.0), Valkey (BSD-3-Clause), RustFS (Apache-2.0), Mailpit (MIT),
nginx (BSD-2-Clause), Jaeger (Apache-2.0, profile `tools` only). They are pulled from their publishers, not redistributed in this
repository.

This review is a developer's check, not legal advice. Repeat it after dependency
updates; have a lawyer confirm it before selling.
