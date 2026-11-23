# Changelog

All notable changes to the Kramio Core. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased] — 1.0.0

### Added

- Quality base: pytest on PostgreSQL, mypy, Ruff, Vitest, Oxlint, Playwright, GitHub
  Actions CI, Dependabot, `justfile`.
- Shared `tenancy` layer: tenant context, role capabilities, `for_tenant()` querysets,
  plan-limit hook, isolation tests for every panel endpoint; extension points for
  modules (`KRAMIO_EXTENSIONS`, frontend `src/modules`).
- OpenAPI schema with Swagger UI, generated TypeScript client, rate limiting on Valkey,
  JSON logs, request IDs, health checks.
- Payments: provider interface and registry, signed and de-duplicated webhooks, full and
  partial refunds, payment retry, expiry of unpaid orders.
- Digital delivery: versioned files, delivery after payment, signed download links,
  limits, access periods, download history, revocation.
- Platform operator role and `platformOnly` navigation for modules.
- Storefront search and category filter; `seed_demo` and demo mode with nightly reset.
- Consent to immediate delivery of digital products at checkout (EU consumer law).
- Production settings for HTTPS behind a proxy and trusted CSRF origins.
- Documentation: getting started, guides (rebranding, checkout defaults, deployment),
  Polish README, `AGENTS.md`; MIT `LICENSE` and a dependency license review.

### Changed

- Product name: Kramio (display names; technical identifiers keep `commerce`).
- Keycloak realm path is read from `OIDC_ISSUER`.

### Fixed

- Multi-line text fields grow with their content (the theme had a fixed height).
