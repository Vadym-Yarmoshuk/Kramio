# Kramio documentation

| Document | For |
|---|---|
| [Getting started](getting-started.md) | Running Kramio locally, accounts, tasks, API overview |
| [Architecture](architecture.md) | Components, modules and data flow |
| [Events and outbox](events-outbox.md) | Domain events, handlers, retries |
| [Extending Kramio](extensions.md) | Tenancy helpers, backend and frontend modules, payment providers |
| [Frontend](frontend.md) | React app structure, theming, translations |
| [Cart and checkout design](cart-checkout-design.md) | Guest cart, order placement, stock |
| [Rebranding](guides/rebranding.md) | Your product name, logo, colours and identifiers |
| [Theming](guides/theming.md) | White and Black themes, colour roles, styling pages without colours |
| [Checkout defaults](guides/checkout-defaults.md) | VAT, shipping, payment and consumer-law settings |
| [Invoices](guides/invoices.md) | Seller settings, automatic and manual invoices, numbering, PDF |
| [Privacy (GDPR)](guides/privacy.md) | Export and erase a customer's data; retention periods |
| [Activity log](guides/activity-log.md) | Who changed what and when: automatic entries, masking, retention |
| [Webhooks](guides/webhooks.md) | Signed outgoing events: payload, signature check, retries, switching off |
| [Notifications](guides/notifications.md) | The panel's notification centre: events, recipients by role, low stock |
| [Getting-started checklist](guides/getting-started-checklist.md) | The overview card that leads a new organization to its first order |
| [Sales reports](guides/sales-reports.md) | Sales per period, product and payment provider; net, VAT, refunds; CSV |
| [Metrics](guides/metrics.md) | Prometheus endpoint: outbox backlog, dead letters, failed payments and webhooks |
| [Tracing](guides/tracing.md) | OpenTelemetry traces from the API through the outbox to the worker; Jaeger locally |
| [Product reviews](guides/product-reviews.md) | Reviews from buyers with a received order, moderation, store answers, ratings in the storefront and SEO |
| [Warehouses and reservations](guides/warehouses.md) | Priority, selling warehouses, orders split over warehouses, reservation period of panel orders |
| [Accessibility and visual tests](guides/accessibility-and-visual-tests.md) | axe checks of key pages and screenshot tests of the stories, in both themes |
| [Lists](guides/lists.md) | Saved filters; bulk actions on products and orders |
| [Catalog cache](guides/catalog-cache.md) | Public catalog answers in Valkey, versions per organization, ETags |
| [Search and sorting](guides/search.md) | Typo-tolerant product search, ranking, storefront sorting, the panel's Ctrl+K window |
| [Emails](guides/emails.md) | HTML emails with the store's brand and language; preview; texts and layout |
| [Two-step verification](guides/two-factor.md) | Require an authenticator app, a security key or a passkey from all members |
| [API keys](guides/api-keys.md) | Organization keys for integrations: roles, revoking, what a key cannot reach |
| [CSV import and export](guides/csv-import-export.md) | Products, stock and orders as CSV; check before import; export history |
| [Product attributes](guides/attributes.md) | Sizes, colours, brands; storefront filters and variant pickers |
| [Store domains](guides/custom-domains.md) | A store on its own domain: DNS records, checks, redirects, buyer sign-in, Caddy |
| [Buyer accounts](guides/buyer-accounts.md) | Buyer sign-up and sign-in (separate Keycloak realm), order history, setup |
| [Shipping](guides/shipping.md) | Carriers, pickup points at checkout, shipments, labels, tracking |
| [Deployment](guides/deployment.md) | Production options |
| [Kubernetes](guides/kubernetes.md) | Helm chart: install, managed services, security, scaling, local kind cluster |
| [Releases and images](guides/releasing.md) | Version tags, GitHub Releases, the images and the Helm chart in GHCR, scans and SBOMs |
| [Security](security.md) | Security model, review results, known limits |
| [Specification](spec.md) | Target scope and status of every area |
| [Implementation status](implementation-status.md) | Plan, decisions and progress (Polish) |
| [Improvement plan](improvement-plan.md) | Plan after v1.0: themes, server, new features (Polish) |
