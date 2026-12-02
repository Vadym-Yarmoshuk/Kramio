# Accessibility and visual tests

Two automatic checks protect the look and the accessibility of the UI (plan U3.20 and
U3.21). Neither replaces a check by a person.

## Accessibility (axe)

`frontend/e2e/accessibility.spec.ts` runs with the other end-to-end tests (`just e2e`).
It opens key pages in the White and the Black theme and runs
[axe](https://github.com/dequelabs/axe-core) with the WCAG 2.1 A and AA rules.

| App | Pages |
|---|---|
| Panel | Overview, orders, order, products, product, store settings, reports, organization |
| Storefront | Home, product, cart, checkout |

Every violation fails the test. The error lists the rule and the elements. Run the test
with `DEBUG_AXE=1` to print the HTML of each element and axe's advice.

An exception goes into `EXCEPTIONS` in the test with the rule, the selector and the
reason. Keep the list short: fix the page instead when you can.

axe finds only part of the problems. Check these by hand when you change a page:

- every action works with the keyboard alone, and the focus is visible;
- a screen reader reads the page in a sensible order, with names for buttons and fields;
- the page still works at 200% zoom and at phone width.

Text contrast in both themes also has unit tests (`src/theme/theme.test.ts`).

## Visual tests (screenshots)

`frontend/visual/stories.spec.ts` takes a screenshot of every Storybook story in both
themes and compares it with the image in `frontend/visual/__screenshots__/`.

- `just visual` builds Storybook and compares the screenshots.
- `just visual-update` writes new images after an intended change. Look at the changed
  images in the diff before you commit them.

Fonts and anti-aliasing differ between systems. The tests therefore run only in the
official Playwright image (`mcr.microsoft.com/playwright`), locally through Docker and in
CI (job "Visual"). Its tag must match the `@playwright/test` version; CI fails with a
message when they differ (update `justfile` and `.github/workflows/ci.yml`).

When the job fails in CI, download the `visual-report` artifact. It shows the expected
image, the new image and the difference.

A new story gets screenshots automatically. Stories must not call the API and must not
show the current date or random data, or the screenshots change on every run.
