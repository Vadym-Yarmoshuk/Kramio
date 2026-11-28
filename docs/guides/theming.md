# Theming

Kramio has two themes: **White** (light) and **Black** (dark). Users pick White, Black or
the system setting in the theme menu of the panel, the storefront and the sign-in page.

All colours live in `frontend/src/theme/`. Pages never set a colour, background or border
themselves. They use theme roles, so one change in the theme restyles every page, and both
themes work without `if dark` branches.

## Where things are

| File | What it holds |
|---|---|
| `theme/tokens.ts` | Raw colour scales: greys, status colours, overlays, the shadow. **The only file with colour values.** |
| `theme/colorSchemes.ts` | The White (`light`) and Black (`dark`) schemes: which grey is the text, the page, a border, a status. |
| `theme/primitives.ts` | Typography (font, sizes, the `hint` variant), corner radius, shadows. |
| `theme/components/` | How MUI components look: buttons, inputs, chips, cards, menus, Data Grid, charts. |
| `theme/layout.tsx` | Small themed layout parts for pages: `SidePanel`, `MediaPlaceholder`, `ThumbnailButton`, ... |
| `theme/branding.ts` | A store's own colour in the storefront, adjusted for contrast in both themes. |

## Roles

`colorSchemes.ts` defines the same roles in both themes. Use these names, not grey values.

| Role | Use |
|---|---|
| `text.primary`, `text.secondary`, `text.disabled` | Text |
| `background.default`, `background.paper`, `background.subtle` | Page, cards and panels, quiet fills (placeholders, tracks) |
| `border.subtle`, `border.default`, `border.strong` | Lines, field borders, hovered borders (`divider` = `border.default`) |
| `primary` | Main actions: black in White, white in Black, the store colour in a branded storefront |
| `success`, `warning`, `error`, `info` | Statuses. Each has `main` and `soft`, `softBorder`, `softText` for chips and alerts. |
| `gradient.hero`, `gradient.page` | Storefront hero and full-page backgrounds |

Every role is also a CSS variable, for example `--kramio-palette-text-secondary`.

## Styling a page

Pages set sizes and spacing with `sx`. Colours come from one of these:

1. **A variant.** `<Typography variant="hint">` is secondary body text. `caption` and
   `overline` are secondary by default. `<Card variant="outlined">` sits on the page colour.
2. **A colour prop with a role name.** `<Button color="error">`, `<Chip color="success">`,
   `<Typography color="textSecondary">`. MUI 9 ignores paths such as `color="text.secondary"`.
3. **A component from `theme/layout.tsx`.** For example, the checkout summary column:

   ```tsx
   // Not this: the page decides colours and borders.
   <Grid size={{ xs: 12, md: 5 }} sx={{ backgroundColor: 'background.paper', borderRight: { md: '1px solid' }, borderColor: { md: 'divider' } }}>

   // This: the page names the part; the theme decides how it looks.
   <SidePanel size={{ xs: 12, md: 5 }}>
   ```

If no variant or layout part fits, add one to `theme/` rather than styling the page.

`npm run theme:check` (part of `just lint` and CI) fails on colour values, palette access,
light/dark branches and colour or border styles outside `src/theme/`. It also checks
frontend modules, so Pro and your own modules follow the same rule.

## Changing the look

- **Another accent or grey tone:** change the scales in `tokens.ts`.
- **Another role mapping** (for example, a lighter page in Black): change `colorSchemes.ts`.
  Keep the same roles in both schemes; a test compares them.
- **A component's look:** change its file in `theme/components/`. Use roles through
  `tokens(theme)`, never a scale value. Each component is in one file only; a test fails
  when two files define the same component, because the later one would replace the first.
- **A third theme** (for example, a brand colour theme): MUI supports two built-in schemes
  (`light`, `dark`). For more, see the MUI guide on
  [color schemes](https://mui.com/material-ui/customization/css-theme-variables/configuration/).

`src/theme/theme.test.ts` checks WCAG contrast in both themes: text 4.5:1 on every surface,
button text 4.5:1, buttons and borders 3:1 to the page, chip and alert text 4.5:1. Run
`just check` after a change.

## Store colours

Merchants set a brand colour per store (Stores → Settings → Branding). The storefront then
uses it as `primary` in both themes. If the colour is too close to the page (a dark navy on
Black, a pale yellow on White), `branding.ts` lightens or darkens it until it has a 3:1
contrast. Button text is black or white, whichever is easier to read.

## Charts

SVG attributes cannot read CSS variables. Charts take colours from `useSeriesColors()` in
`theme/hooks.ts`, which reads the active scheme.
