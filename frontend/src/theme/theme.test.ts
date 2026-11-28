import { describe, expect, it } from 'vitest';
import { getContrastRatio } from '@mui/material/styles';
import { createAppTheme } from './AppTheme';
import { colorSchemes } from './colorSchemes';
import { componentGroups } from './components';
import { panelComponentGroups } from './components/panel';
import { MAIN_COLORS, STATUS_COLORS } from './utils';

// WCAG 2.2: 4.5:1 for text (1.4.3), 3:1 for buttons, borders and icons (1.4.11).
const TEXT = 4.5;
const UI = 3;

describe.each([
  ['White', 'light'],
  ['Black', 'dark'],
] as const)('%s theme', (_name, scheme) => {
  const palette = createAppTheme().colorSchemes[scheme]!.palette;
  const surfaces = {
    default: palette.background.default,
    paper: palette.background.paper,
    subtle: palette.background.subtle,
  };

  it.each(Object.entries(surfaces))('text is readable on the %s surface', (_surface, background) => {
    expect(getContrastRatio(palette.text.primary, background)).toBeGreaterThanOrEqual(TEXT);
    expect(getContrastRatio(palette.text.secondary, background)).toBeGreaterThanOrEqual(TEXT);
  });

  it.each(MAIN_COLORS)('%s buttons have readable text and stand out from the page', (color) => {
    expect(getContrastRatio(palette[color].contrastText, palette[color].main)).toBeGreaterThanOrEqual(TEXT);
    expect(getContrastRatio(palette[color].main, palette.background.default)).toBeGreaterThanOrEqual(UI);
  });

  it.each(STATUS_COLORS)('%s chips and alerts have readable text', (color) => {
    const { soft, softText } = palette[color];
    expect(soft && softText).toBeTruthy();
    expect(getContrastRatio(softText!, soft!)).toBeGreaterThanOrEqual(TEXT);
  });
});

describe('theme structure', () => {
  it('defines each component override in one group only', () => {
    const seen = new Map<string, string>();
    for (const [group, overrides] of Object.entries({ ...componentGroups, ...panelComponentGroups })) {
      for (const component of Object.keys(overrides)) {
        expect(seen.get(component), `${component} is in ${seen.get(component)} and ${group}`).toBeUndefined();
        seen.set(component, group);
      }
    }
  });

  it('builds both colour schemes from the same roles', () => {
    const roles = (scheme: 'light' | 'dark') => Object.keys(colorSchemes[scheme].palette).toSorted();
    expect(roles('dark')).toEqual(roles('light'));
  });
});
