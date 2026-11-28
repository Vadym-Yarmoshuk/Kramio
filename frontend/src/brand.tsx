/**
 * Branding of the SaaS product itself (merchant panel and sign-in page).
 * Rename the product with VITE_APP_NAME, or replace BrandMark with your own logo.
 * Each store's storefront has its own branding (logo, colour, tagline) set in the panel.
 */
import Box from '@mui/material/Box';
import SvgIcon from '@mui/material/SvgIcon';
import Typography from '@mui/material/Typography';
import { paletteVar } from './theme/utils';

export const APP_NAME: string = import.meta.env.VITE_APP_NAME || 'Kramio';

/** A neutral geometric mark in the theme's primary colour (black in White, white in Black). */
export function BrandMark({ size = 28 }: { size?: number }) {
  // SVG attributes cannot read CSS variables, so the line colour is a style.
  const line = { stroke: paletteVar('primary.contrastText') };
  return (
    <SvgIcon color="primary" viewBox="0 0 32 32" aria-hidden sx={{ width: size, height: size, flexShrink: 0 }}>
      <rect x="2" y="2" width="28" height="28" rx="8" />
      <path d="M10 12h12l-1.5 9h-9z" fill="none" strokeWidth="2" strokeLinejoin="round" style={line} />
      <path d="M13 12a3 3 0 0 1 6 0" fill="none" strokeWidth="2" strokeLinecap="round" style={line} />
    </SvgIcon>
  );
}

export function BrandLogo() {
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
      <BrandMark />
      <Typography color="textPrimary" sx={{ fontWeight: 700, whiteSpace: 'nowrap' }}>
        {APP_NAME}
      </Typography>
    </Box>
  );
}
