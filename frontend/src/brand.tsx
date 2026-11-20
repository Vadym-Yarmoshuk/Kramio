/**
 * Branding of the SaaS product itself (merchant panel and sign-in page).
 * Rename the product with VITE_APP_NAME, or replace BrandMark with your own logo.
 * Each store's storefront has its own branding (logo, colour, tagline) set in the panel.
 */
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';

export const APP_NAME: string = import.meta.env.VITE_APP_NAME || 'Commerce Platform';

/** A neutral geometric mark that follows the theme's primary colour. */
export function BrandMark({ size = 28 }: { size?: number }) {
  return (
    <Box
      component="svg"
      viewBox="0 0 32 32"
      aria-hidden
      sx={{ width: size, height: size, color: 'primary.main', flexShrink: 0 }}
    >
      <rect x="2" y="2" width="28" height="28" rx="8" fill="currentColor" />
      <path d="M10 12h12l-1.5 9h-9z" fill="none" stroke="#fff" strokeWidth="2" strokeLinejoin="round" />
      <path d="M13 12a3 3 0 0 1 6 0" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
    </Box>
  );
}

export function BrandLogo() {
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
      <BrandMark />
      <Typography sx={{ fontWeight: 700, color: 'text.primary', whiteSpace: 'nowrap' }}>{APP_NAME}</Typography>
    </Box>
  );
}
