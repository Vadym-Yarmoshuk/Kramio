// Lists, chips, typography and icons (adapted from the MUI shared-theme template, MIT).
import type { Components, Theme } from '@mui/material/styles';
import { buttonBaseClasses } from '@mui/material/ButtonBase';
import { chipClasses } from '@mui/material/Chip';
import { iconButtonClasses } from '@mui/material/IconButton';
import { svgIconClasses } from '@mui/material/SvgIcon';
import { typographyClasses } from '@mui/material/Typography';
import { STATUS_COLORS, tokens } from '../utils';

export const dataDisplayCustomizations: Components<Theme> = {
  MuiTypography: {
    defaultProps: {
      // MUI's default mapping plus the Kramio `hint` variant.
      variantMapping: {
        h1: 'h1',
        h2: 'h2',
        h3: 'h3',
        h4: 'h4',
        h5: 'h5',
        h6: 'h6',
        subtitle1: 'h6',
        subtitle2: 'h6',
        body1: 'p',
        body2: 'p',
        inherit: 'p',
        hint: 'p',
      },
    },
    styleOverrides: {
      root: ({ theme }) => ({
        variants: [
          {
            // Secondary text by default. A `color` prop still wins (e.g. color="error").
            props: (props) =>
              (props.variant === 'hint' || props.variant === 'caption' || props.variant === 'overline') &&
              !props.color,
            style: { color: tokens(theme).palette.text.secondary },
          },
        ],
      }),
    },
  },
  MuiList: {
    styleOverrides: {
      root: { padding: '8px', display: 'flex', flexDirection: 'column', gap: 0 },
    },
  },
  MuiListItem: {
    styleOverrides: {
      root: ({ theme }) => ({
        [`& .${svgIconClasses.root}`]: {
          width: '1rem',
          height: '1rem',
          color: tokens(theme).palette.text.secondary,
        },
        [`& .${typographyClasses.root}`]: { fontWeight: 500 },
        [`& .${buttonBaseClasses.root}`]: {
          display: 'flex',
          gap: 8,
          padding: '2px 8px',
          borderRadius: tokens(theme).shape.borderRadius,
          opacity: 0.7,
          '&.Mui-selected': {
            opacity: 1,
            backgroundColor: tokens(theme).palette.action.selected,
            [`& .${svgIconClasses.root}`]: { color: tokens(theme).palette.text.primary },
            '&:focus-visible, &:hover': { backgroundColor: tokens(theme).palette.action.selected },
          },
          '&:focus-visible': { backgroundColor: 'transparent' },
        },
      }),
    },
  },
  MuiListItemText: {
    styleOverrides: {
      primary: ({ theme }) => ({
        fontSize: theme.typography.body2.fontSize,
        fontWeight: 500,
        lineHeight: theme.typography.body2.lineHeight,
      }),
      secondary: ({ theme }) => ({
        fontSize: theme.typography.caption.fontSize,
        lineHeight: theme.typography.caption.lineHeight,
      }),
    },
  },
  MuiListSubheader: {
    styleOverrides: {
      root: ({ theme }) => ({
        backgroundColor: 'transparent',
        padding: '4px 8px',
        fontSize: theme.typography.caption.fontSize,
        fontWeight: 500,
        lineHeight: theme.typography.caption.lineHeight,
      }),
    },
  },
  MuiListItemIcon: {
    styleOverrides: {
      root: { minWidth: 0 },
    },
  },
  MuiChip: {
    defaultProps: {
      size: 'small',
    },
    styleOverrides: {
      root: ({ theme }) => ({
        border: '1px solid',
        borderRadius: '999px',
        [`& .${chipClasses.label}`]: { fontWeight: 600 },
        variants: [
          {
            props: { color: 'default' },
            style: {
              borderColor: tokens(theme).palette.border.default,
              backgroundColor: tokens(theme).palette.background.subtle,
              [`& .${chipClasses.label}, & .${chipClasses.icon}`]: { color: tokens(theme).palette.text.secondary },
            },
          },
          // Status chips (order and payment states) use the soft colours of their status.
          ...STATUS_COLORS.map((color) => ({
            props: { color },
            style: {
              borderColor: tokens(theme).palette[color].softBorder,
              backgroundColor: tokens(theme).palette[color].soft,
              [`& .${chipClasses.label}, & .${chipClasses.icon}`]: { color: tokens(theme).palette[color].softText },
            },
          })),
          {
            props: { size: 'small' },
            style: {
              maxHeight: 20,
              [`& .${chipClasses.label}`]: { fontSize: theme.typography.caption.fontSize },
              [`& .${svgIconClasses.root}`]: { fontSize: theme.typography.caption.fontSize },
            },
          },
          {
            props: { size: 'medium' },
            style: { [`& .${chipClasses.label}`]: { fontSize: theme.typography.caption.fontSize } },
          },
        ],
      }),
    },
  },
  MuiTablePagination: {
    styleOverrides: {
      actions: {
        display: 'flex',
        gap: 8,
        marginRight: 6,
        [`& .${iconButtonClasses.root}`]: { minWidth: 0, width: 36, height: 36 },
      },
    },
  },
  MuiIcon: {
    defaultProps: {
      fontSize: 'small',
    },
    styleOverrides: {
      root: {
        variants: [{ props: { fontSize: 'small' }, style: { fontSize: '1rem' } }],
      },
    },
  },
};
