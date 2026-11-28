import { alpha, type Theme } from '@mui/material/styles';

/** Prefix of the theme's CSS variables, e.g. `--kramio-palette-primary-main`. */
export const CSS_VAR_PREFIX = 'kramio';

/** The HTML attribute that holds the active colour scheme (`light` or `dark`). */
export const COLOR_SCHEME_ATTRIBUTE = 'data-mui-color-scheme';

/** Selector for styles of the Black (dark) scheme on an element inside the page. */
export const DARK_SCHEME_SELECTOR = `[${COLOR_SCHEME_ATTRIBUTE}="dark"] &`;

/**
 * Theme values as CSS variables (`var(--kramio-…)`). One style then works in both colour
 * schemes, because the browser switches the variable values.
 */
export const tokens = (theme: Theme) => theme.vars || theme;

export type MainColor = 'primary' | 'secondary' | 'error' | 'warning' | 'info' | 'success';
export const MAIN_COLORS: MainColor[] = ['primary', 'secondary', 'error', 'warning', 'info', 'success'];
export const STATUS_COLORS = ['success', 'error', 'warning', 'info'] as const;

/** A palette colour with opacity; follows the colour scheme and a store's brand colour. */
export function translucent(theme: Theme, color: MainColor, opacity: number): string {
  return theme.vars
    ? `rgba(${theme.vars.palette[color].mainChannel} / ${opacity})`
    : alpha(theme.palette[color].main, opacity);
}

/** Keyboard focus outline shared by buttons, inputs and links. */
export function focusRing(theme: Theme, offset = '2px') {
  return { outline: `3px solid ${translucent(theme, 'primary', 0.4)}`, outlineOffset: offset };
}

/**
 * A palette role as a CSS variable, for places without the theme object, such as SVG
 * styles. Example: `paletteVar('primary.contrastText')`.
 */
export function paletteVar(role: string): string {
  return `var(--${CSS_VAR_PREFIX}-palette-${role.replace(/\./g, '-')})`;
}
