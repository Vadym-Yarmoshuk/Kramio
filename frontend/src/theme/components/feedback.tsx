// Alerts, dialogs and progress (adapted from the MUI shared-theme template, MIT).
import type { Components, Theme } from '@mui/material/styles';
import { alertClasses } from '@mui/material/Alert';
import { STATUS_COLORS, tokens } from '../utils';

export const feedbackCustomizations: Components<Theme> = {
  MuiAlert: {
    styleOverrides: {
      root: ({ theme }) => ({
        borderRadius: 10,
        border: '1px solid',
        variants: STATUS_COLORS.map((severity) => ({
          // Each severity has its own soft colour (the template painted every alert orange).
          props: { variant: 'standard' as const, severity },
          style: {
            color: tokens(theme).palette.text.primary,
            backgroundColor: tokens(theme).palette[severity].soft,
            borderColor: tokens(theme).palette[severity].softBorder,
            [`& .${alertClasses.icon}`]: { color: tokens(theme).palette[severity].main },
          },
        })),
      }),
    },
  },
  MuiDialog: {
    styleOverrides: {
      paper: ({ theme }) => ({
        borderRadius: '10px',
        border: '1px solid',
        borderColor: tokens(theme).palette.divider,
      }),
    },
  },
  MuiLinearProgress: {
    styleOverrides: {
      root: ({ theme }) => ({
        height: 8,
        borderRadius: 8,
        backgroundColor: tokens(theme).palette.background.subtle,
      }),
    },
  },
};
