import { darken, decomposeColor, getContrastRatio, hexToRgb, hslToRgb, lighten } from '@mui/material/styles';
import { colorSchemes } from './colorSchemes';
import { neutral } from './tokens';
import { CSS_VAR_PREFIX, DARK_SCHEME_SELECTOR } from './utils';

const HEX = /^#[0-9a-fA-F]{6}$/;

/** Example value for the store colour field and the colour picker's start value. */
export const BRAND_COLOR_EXAMPLE = '#3157D5';

/** Minimum contrast of a store colour to the page: WCAG 1.4.11 for buttons and borders. */
export const BRAND_MIN_CONTRAST = 3;

export function isHexColor(value: string | null | undefined): value is string {
  return !!value && HEX.test(value);
}

function rgbChannels(color: string): string {
  const rgb = color.startsWith('#') ? hexToRgb(color) : color.startsWith('hsl') ? hslToRgb(color) : color;
  return decomposeColor(rgb)
    .values.slice(0, 3)
    .map((value) => Math.round(value))
    .join(' ');
}

/**
 * Lightens (on a dark page) or darkens (on a light page) a colour until it has the minimum
 * contrast to the page. A dark navy stays visible in the Black theme, a pale yellow in White.
 */
export function withContrast(color: string, background: string): string {
  const pageIsDark = getContrastRatio(neutral[0], background) > getContrastRatio(neutral[1000], background);
  let result = color;
  for (let step = 1; step <= 10 && getContrastRatio(result, background) < BRAND_MIN_CONTRAST; step += 1) {
    result = pageIsDark ? lighten(color, step / 10) : darken(color, step / 10);
  }
  return result;
}

function primaryVars(color: string, background: string): Record<string, string> {
  const main = withContrast(color, background);
  const light = lighten(main, 0.25);
  const dark = darken(main, 0.25);
  const contrastText =
    getContrastRatio(main, neutral[0]) >= getContrastRatio(main, neutral[1000]) ? neutral[0] : neutral[1000];
  const name = (token: string) => `--${CSS_VAR_PREFIX}-palette-primary-${token}`;
  return {
    [name('main')]: main,
    [name('light')]: light,
    [name('dark')]: dark,
    [name('contrastText')]: contrastText,
    [name('mainChannel')]: rgbChannels(main),
    [name('lightChannel')]: rgbChannels(light),
    [name('darkChannel')]: rgbChannels(dark),
    [name('contrastTextChannel')]: rgbChannels(contrastText),
  };
}

/**
 * Styles for `sx` that recolour the primary palette with one store's colour, in both the
 * White and the Black theme.
 *
 * The theme uses CSS variables, so overriding them on the storefront root restyles every
 * descendant without a second ThemeProvider. The colour comes from the merchant: it is
 * validated here again, because MUI writes theme values into the stylesheet as they are.
 */
export function brandColorStyles(color: string | null | undefined): Record<string, unknown> {
  if (!isHexColor(color)) return {};
  return {
    ...primaryVars(color, colorSchemes.light.palette.background.default),
    [DARK_SCHEME_SELECTOR]: primaryVars(color, colorSchemes.dark.palette.background.default),
  };
}
