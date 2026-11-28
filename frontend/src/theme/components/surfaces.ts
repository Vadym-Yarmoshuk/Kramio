// Cards, paper and accordions (adapted from the MUI shared-theme template, MIT).
import type { Components, Theme } from '@mui/material/styles';
import { tokens } from '../utils';

export const surfacesCustomizations: Components<Theme> = {
  MuiAccordion: {
    defaultProps: {
      elevation: 0,
      disableGutters: true,
    },
    styleOverrides: {
      root: ({ theme }) => ({
        padding: 4,
        overflow: 'clip',
        backgroundColor: tokens(theme).palette.background.default,
        border: '1px solid',
        borderColor: tokens(theme).palette.divider,
        ':before': { backgroundColor: 'transparent' },
        '&:not(:last-of-type)': { borderBottom: 'none' },
        '&:first-of-type': {
          borderTopLeftRadius: tokens(theme).shape.borderRadius,
          borderTopRightRadius: tokens(theme).shape.borderRadius,
        },
        '&:last-of-type': {
          borderBottomLeftRadius: tokens(theme).shape.borderRadius,
          borderBottomRightRadius: tokens(theme).shape.borderRadius,
        },
      }),
    },
  },
  MuiAccordionSummary: {
    styleOverrides: {
      root: ({ theme }) => ({
        border: 'none',
        borderRadius: 8,
        '&:hover': { backgroundColor: tokens(theme).palette.action.hover },
        '&:focus-visible': { backgroundColor: 'transparent' },
      }),
    },
  },
  MuiAccordionDetails: {
    styleOverrides: {
      root: { mb: 20, border: 'none' },
    },
  },
  MuiPaper: {
    defaultProps: {
      elevation: 0,
    },
  },
  MuiCard: {
    styleOverrides: {
      root: ({ theme }) => ({
        padding: 16,
        gap: 16,
        transition: 'all 100ms ease',
        backgroundColor: tokens(theme).palette.background.paper,
        borderRadius: tokens(theme).shape.borderRadius,
        border: '1px solid',
        borderColor: tokens(theme).palette.divider,
        boxShadow: 'none',
        variants: [
          {
            // Outlined cards sit on the page colour (product cards, panels inside cards).
            props: { variant: 'outlined' },
            style: { backgroundColor: tokens(theme).palette.background.default },
          },
        ],
      }),
    },
  },
  MuiCardContent: {
    styleOverrides: {
      root: { padding: 0, '&:last-child': { paddingBottom: 0 } },
    },
  },
  MuiCardHeader: {
    styleOverrides: {
      root: { padding: 0 },
    },
  },
  MuiCardActions: {
    styleOverrides: {
      root: { padding: 0 },
    },
  },
};
