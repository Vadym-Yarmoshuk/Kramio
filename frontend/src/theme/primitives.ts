// Typography, shape and shadows (sizes adapted from the MUI shared-theme template, MIT).
import { createTheme, type Shadows } from '@mui/material/styles';
import { paletteVar } from './utils';

const defaultTheme = createTheme();
const rem = defaultTheme.typography.pxToRem;

export const typography = {
  fontFamily: 'Inter, sans-serif',
  h1: { fontSize: rem(48), fontWeight: 600, lineHeight: 1.2, letterSpacing: -0.5 },
  h2: { fontSize: rem(36), fontWeight: 600, lineHeight: 1.2 },
  h3: { fontSize: rem(30), lineHeight: 1.2 },
  h4: { fontSize: rem(24), fontWeight: 600, lineHeight: 1.5 },
  h5: { fontSize: rem(20), fontWeight: 600 },
  h6: { fontSize: rem(18), fontWeight: 600 },
  subtitle1: { fontSize: rem(18) },
  subtitle2: { fontSize: rem(14), fontWeight: 500 },
  body1: { fontSize: rem(14) },
  body2: { fontSize: rem(14), fontWeight: 400 },
  caption: { fontSize: rem(12), fontWeight: 400 },
  // Same size as body text; the colour (text.secondary) comes from the MuiTypography override.
  hint: { fontSize: rem(14), fontWeight: 400, lineHeight: 1.43 },
};

export const shape = { borderRadius: 8 };

/** Elevation 1 is the theme's own shadow (per colour scheme); the others are MUI defaults. */
export const shadows = ['none', paletteVar('baseShadow'), ...defaultTheme.shadows.slice(2)] as Shadows;
