import { describe, expect, it } from 'vitest';
import { getContrastRatio } from '@mui/material/styles';
import { BRAND_MIN_CONTRAST, brandColorStyles, isHexColor, withContrast } from './branding';
import { colorSchemes } from './colorSchemes';
import { DARK_SCHEME_SELECTOR } from './utils';

const WHITE_PAGE = colorSchemes.light.palette.background.default;
const BLACK_PAGE = colorSchemes.dark.palette.background.default;

describe('isHexColor', () => {
  it('accepts only #RRGGBB values', () => {
    expect(isHexColor('#3157d5')).toBe(true);
    expect(isHexColor('#ABCDEF')).toBe(true);
    expect(isHexColor('red')).toBe(false);
    expect(isHexColor('#fff')).toBe(false);
    expect(isHexColor('url(x)')).toBe(false);
    expect(isHexColor(null)).toBe(false);
  });
});

describe('brandColorStyles', () => {
  it('ignores values that are not hex colours, so they never reach the stylesheet', () => {
    expect(brandColorStyles('red; } body { display:none')).toEqual({});
    expect(brandColorStyles(null)).toEqual({});
  });

  it('sets the primary palette and its channels for both themes', () => {
    const styles = brandColorStyles('#336699');
    expect(styles['--kramio-palette-primary-main']).toBe('#336699');
    expect(styles['--kramio-palette-primary-mainChannel']).toBe('51 102 153');
    expect(styles['--kramio-palette-primary-light']).toMatch(/^rgb\(/);
    const dark = styles[DARK_SCHEME_SELECTOR] as Record<string, string>;
    expect(dark['--kramio-palette-primary-main']).toBeDefined();
    expect(dark['--kramio-palette-primary-mainChannel']).toMatch(/^\d+ \d+ \d+$/);
  });

  it('picks readable text for the brand colour', () => {
    const navy = brandColorStyles('#1a237e') as Record<string, string>;
    const yellow = brandColorStyles('#ffeb3b') as Record<string, Record<string, string>>;
    expect(getContrastRatio(navy['--kramio-palette-primary-main'], navy['--kramio-palette-primary-contrastText'])).toBeGreaterThanOrEqual(4.5);
    const darkYellow = yellow[DARK_SCHEME_SELECTOR];
    expect(getContrastRatio(darkYellow['--kramio-palette-primary-main'], darkYellow['--kramio-palette-primary-contrastText'])).toBeGreaterThanOrEqual(4.5);
  });
});

describe('withContrast', () => {
  it('keeps a colour that is already visible', () => {
    expect(withContrast('#3157D5', WHITE_PAGE)).toBe('#3157D5');
  });

  it('lightens a dark colour on the Black page and darkens a pale one on the White page', () => {
    const navyOnBlack = withContrast('#1a237e', BLACK_PAGE);
    const yellowOnWhite = withContrast('#ffeb3b', WHITE_PAGE);
    expect(getContrastRatio(navyOnBlack, BLACK_PAGE)).toBeGreaterThanOrEqual(BRAND_MIN_CONTRAST);
    expect(getContrastRatio(yellowOnWhite, WHITE_PAGE)).toBeGreaterThanOrEqual(BRAND_MIN_CONTRAST);
  });
});
