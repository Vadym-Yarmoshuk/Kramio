import { darken, getContrastRatio, lighten } from '@mui/material/styles';

const HEX = /^#[0-9a-fA-F]{6}$/;

export function isHexColor(value: string | null | undefined): value is string {
  return !!value && HEX.test(value);
}

function channel(hex: string): string {
  const value = parseInt(hex.slice(1), 16);
  return `${(value >> 16) & 255} ${(value >> 8) & 255} ${value & 255}`;
}

/**
 * CSS variables that recolour the primary palette for one store's storefront.
 *
 * The theme uses CSS theme variables with the `template` prefix, so overriding them on
 * the storefront root restyles every descendant without a second ThemeProvider.
 * The colour comes from the merchant: it is validated here again, because MUI writes
 * theme values into the stylesheet as they are.
 */
export function brandColorVars(color: string | null | undefined): Record<string, string> {
  if (!isHexColor(color)) return {};
  const light = lighten(color, 0.25);
  const dark = darken(color, 0.25);
  const contrastText = getContrastRatio(color, '#fff') >= 3 ? '#fff' : '#000';
  const toHex = (rgb: string) =>
    `#${rgb
      .match(/\d+/g)!
      .slice(0, 3)
      .map((part) => Number(part).toString(16).padStart(2, '0'))
      .join('')}`;
  const lightHex = toHex(light);
  const darkHex = toHex(dark);
  return {
    '--template-palette-primary-main': color,
    '--template-palette-primary-light': lightHex,
    '--template-palette-primary-dark': darkHex,
    '--template-palette-primary-contrastText': contrastText,
    '--template-palette-primary-mainChannel': channel(color),
    '--template-palette-primary-lightChannel': channel(lightHex),
    '--template-palette-primary-darkChannel': channel(darkHex),
  };
}
