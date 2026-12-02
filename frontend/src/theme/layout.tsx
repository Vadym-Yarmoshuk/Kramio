/**
 * Small layout components whose colours come from the theme. Pages use them instead of
 * setting backgrounds, borders or colours in `sx` (npm run theme:check enforces this).
 * Pages still set sizes and spacing with `sx`.
 */
import Grid from '@mui/material/Grid';
import Stack from '@mui/material/Stack';
import Toolbar from '@mui/material/Toolbar';
import { styled } from '@mui/material/styles';
import { focusRing, tokens } from './utils';

/** Side column of a two-column page (checkout summary): paper surface, line on the right. */
export const SidePanel = styled(Grid)(({ theme }) => ({
  display: 'none',
  flexDirection: 'column',
  gap: theme.spacing(4),
  padding: theme.spacing(6, 6, 0),
  backgroundColor: tokens(theme).palette.background.paper,
  [theme.breakpoints.up('md')]: {
    display: 'flex',
    borderRight: '1px solid',
    borderColor: tokens(theme).palette.divider,
  },
}));

/** Shown instead of a missing image. Give it a size with `sx`. */
export const MediaPlaceholder = styled('div')(({ theme }) => ({
  display: 'grid',
  placeItems: 'center',
  backgroundColor: tokens(theme).palette.background.subtle,
}));

/** A small image as a CSS background (pass `style={{ backgroundImage }}`), with a quiet fill. */
export const MediaThumb = styled('div')(({ theme }) => ({
  flexShrink: 0,
  borderRadius: theme.shape.borderRadius,
  backgroundColor: tokens(theme).palette.background.subtle,
  backgroundSize: 'cover',
  backgroundPosition: 'center',
}));

/** An image thumbnail that selects a picture; the selected one has a primary border. */
export const ThumbnailButton = styled('button', {
  shouldForwardProp: (prop) => prop !== 'selected',
})<{ selected?: boolean }>(({ theme }) => ({
  width: 72,
  height: 72,
  padding: 0,
  flexShrink: 0,
  cursor: 'pointer',
  border: '2px solid transparent',
  borderRadius: theme.shape.borderRadius,
  backgroundColor: tokens(theme).palette.background.subtle,
  backgroundSize: 'cover',
  backgroundPosition: 'center',
  '&:focus-visible': focusRing(theme),
  variants: [{ props: { selected: true }, style: { borderColor: tokens(theme).palette.primary.main } }],
}));

/** The store's answer under a review: a quiet fill and a rule on the left. */
export const ReplyBox = styled('div')(({ theme }) => ({
  padding: theme.spacing(1.5, 2),
  borderLeft: '3px solid',
  borderColor: tokens(theme).palette.divider,
  borderRadius: theme.shape.borderRadius,
  backgroundColor: tokens(theme).palette.background.subtle,
}));

/** A framed preview area (store logo): page colour, thin border, centred content. */
export const FramedArea = styled('div')(({ theme }) => ({
  display: 'grid',
  placeItems: 'center',
  overflow: 'hidden',
  border: '1px solid',
  borderColor: tokens(theme).palette.divider,
  borderRadius: Number(theme.shape.borderRadius) * 2,
  backgroundColor: tokens(theme).palette.background.default,
}));

/** The native colour picker, without its browser frame (inside a text field adornment). */
export const ColorSwatchInput = styled('input')({
  width: 28,
  height: 28,
  padding: 0,
  border: 0,
  background: 'none',
  cursor: 'pointer',
});

/** Soft gradient behind the storefront hero. */
export const HeroBackdrop = styled('div')(({ theme }) => ({
  width: '100%',
  backgroundRepeat: 'no-repeat',
  backgroundImage: tokens(theme).palette.gradient.hero,
}));

/** Full-height page with the theme's page gradient behind it (sign-in). */
export const GradientPage = styled(Stack)(({ theme }) => ({
  minHeight: '100dvh',
  padding: theme.spacing(2),
  [theme.breakpoints.up('sm')]: { padding: theme.spacing(4) },
  '&::before': {
    content: '""',
    display: 'block',
    position: 'absolute',
    zIndex: -1,
    inset: 0,
    backgroundImage: tokens(theme).palette.gradient.page,
    backgroundRepeat: 'no-repeat',
  },
}));

/** Floating, translucent toolbar of the storefront header (from the MUI Marketing template, MIT). */
export const FloatingToolbar = styled(Toolbar)(({ theme }) => ({
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  flexShrink: 0,
  borderRadius: `calc(${theme.shape.borderRadius}px + 8px)`,
  backdropFilter: 'blur(24px)',
  border: '1px solid',
  borderColor: tokens(theme).palette.divider,
  backgroundColor: theme.vars
    ? `rgba(${theme.vars.palette.background.defaultChannel} / 0.4)`
    : theme.palette.background.default,
  boxShadow: tokens(theme).shadows[1],
  padding: '8px 12px',
}));

/**
 * A sandboxed frame for an email preview. `scheme` sets the frame's colour scheme, so the
 * email's own `prefers-color-scheme` styles show its light or dark version.
 */
export const EmailFrame = styled('iframe', {
  shouldForwardProp: (prop) => prop !== 'scheme',
})<{ scheme: 'light' | 'dark' }>(({ theme, scheme }) => ({
  display: 'block',
  width: '100%',
  height: 720,
  colorScheme: scheme,
  border: '1px solid',
  borderColor: tokens(theme).palette.divider,
  borderRadius: Number(theme.shape.borderRadius) * 2,
}));
