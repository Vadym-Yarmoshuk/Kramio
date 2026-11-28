// Buttons and form controls (structure adapted from the MUI shared-theme template, MIT).
import type { Components, Theme } from '@mui/material/styles';
import { formHelperTextClasses } from '@mui/material/FormHelperText';
import { inputBaseClasses } from '@mui/material/InputBase';
import { inputLabelClasses } from '@mui/material/InputLabel';
import { outlinedInputClasses } from '@mui/material/OutlinedInput';
import { svgIconClasses } from '@mui/material/SvgIcon';
import { toggleButtonClasses } from '@mui/material/ToggleButton';
import CheckBoxOutlineBlankRoundedIcon from '@mui/icons-material/CheckBoxOutlineBlankRounded';
import CheckRoundedIcon from '@mui/icons-material/CheckRounded';
import RemoveRoundedIcon from '@mui/icons-material/RemoveRounded';
import { focusRing, MAIN_COLORS, tokens, translucent } from '../utils';

export const inputsCustomizations: Components<Theme> = {
  MuiButtonBase: {
    defaultProps: {
      disableTouchRipple: true,
      disableRipple: true,
    },
    styleOverrides: {
      root: ({ theme }) => ({
        boxSizing: 'border-box',
        transition: 'all 100ms ease-in',
        '&:focus-visible': focusRing(theme),
      }),
    },
  },
  MuiButton: {
    styleOverrides: {
      root: ({ theme }) => ({
        boxShadow: 'none',
        borderRadius: tokens(theme).shape.borderRadius,
        textTransform: 'none',
        '&:hover, &:active': { boxShadow: 'none' },
        variants: [
          { props: { size: 'small' }, style: { height: '2.25rem', padding: '8px 12px' } },
          { props: { size: 'medium' }, style: { height: '2.5rem' } },
          // Contained buttons fade a little on hover. This works in both themes and with
          // any store colour, where a fixed "darker" shade would not.
          ...MAIN_COLORS.map((color) => ({
            props: { variant: 'contained' as const, color },
            style: { '&:hover': { backgroundColor: translucent(theme, color, 0.85) } },
          })),
          {
            // Default outlined buttons are neutral; coloured ones keep the MUI colours.
            props: { variant: 'outlined', color: 'primary' },
            style: {
              color: tokens(theme).palette.text.primary,
              borderColor: tokens(theme).palette.border.default,
              '&:hover': {
                backgroundColor: tokens(theme).palette.action.hover,
                borderColor: tokens(theme).palette.border.strong,
              },
            },
          },
        ],
      }),
    },
  },
  MuiIconButton: {
    styleOverrides: {
      root: ({ theme }) => ({
        boxShadow: 'none',
        borderRadius: tokens(theme).shape.borderRadius,
        textTransform: 'none',
        fontWeight: theme.typography.fontWeightMedium,
        letterSpacing: 0,
        border: '1px solid',
        borderColor: tokens(theme).palette.border.default,
        backgroundColor: 'transparent',
        '&:hover': {
          backgroundColor: tokens(theme).palette.action.hover,
          borderColor: tokens(theme).palette.border.strong,
        },
        '&:active': { backgroundColor: tokens(theme).palette.action.selected },
        variants: [
          // Only the default colour: color="error" and others keep their own colour.
          { props: { color: 'default' }, style: { color: tokens(theme).palette.text.primary } },
          {
            props: { size: 'small' },
            style: {
              width: '2.25rem',
              height: '2.25rem',
              padding: '0.25rem',
              [`& .${svgIconClasses.root}`]: { fontSize: '1rem' },
            },
          },
          { props: { size: 'medium' }, style: { width: '2.5rem', height: '2.5rem' } },
        ],
      }),
    },
  },
  MuiToggleButtonGroup: {
    styleOverrides: {
      root: {
        borderRadius: '10px',
      },
    },
  },
  MuiToggleButton: {
    styleOverrides: {
      root: ({ theme }) => ({
        padding: '8px 14px',
        textTransform: 'none',
        borderRadius: '10px',
        fontWeight: 500,
        color: tokens(theme).palette.text.secondary,
        borderColor: tokens(theme).palette.border.default,
        [`&.${toggleButtonClasses.selected}`]: {
          color: tokens(theme).palette.text.primary,
          backgroundColor: tokens(theme).palette.action.selected,
        },
      }),
    },
  },
  MuiCheckbox: {
    defaultProps: {
      disableRipple: true,
      icon: <CheckBoxOutlineBlankRoundedIcon sx={{ color: 'transparent' }} />,
      checkedIcon: <CheckRoundedIcon sx={{ height: 14, width: 14 }} />,
      indeterminateIcon: <RemoveRoundedIcon sx={{ height: 14, width: 14 }} />,
    },
    styleOverrides: {
      root: ({ theme }) => ({
        margin: 10,
        height: 16,
        width: 16,
        borderRadius: 5,
        border: '1px solid',
        borderColor: tokens(theme).palette.border.strong,
        backgroundColor: tokens(theme).palette.background.default,
        transition: 'border-color, background-color, 120ms ease-in',
        '&:hover': { borderColor: tokens(theme).palette.primary.main },
        '&.Mui-focusVisible': { ...focusRing(theme), borderColor: tokens(theme).palette.primary.main },
        '&.Mui-checked, &.MuiCheckbox-indeterminate': {
          color: tokens(theme).palette.primary.contrastText,
          backgroundColor: tokens(theme).palette.primary.main,
          borderColor: tokens(theme).palette.primary.main,
          '&:hover': { backgroundColor: translucent(theme, 'primary', 0.85) },
        },
      }),
    },
  },
  MuiInputBase: {
    styleOverrides: {
      root: { border: 'none' },
      input: ({ theme }) => ({
        '&::placeholder': { opacity: 1, color: tokens(theme).palette.text.secondary },
      }),
    },
  },
  MuiOutlinedInput: {
    styleOverrides: {
      input: { padding: 0 },
      root: ({ theme }) => ({
        padding: '8px 12px',
        color: tokens(theme).palette.text.primary,
        borderRadius: tokens(theme).shape.borderRadius,
        border: '1px solid',
        borderColor: tokens(theme).palette.border.default,
        backgroundColor: tokens(theme).palette.background.default,
        transition: 'border 120ms ease-in',
        '&:hover': { borderColor: tokens(theme).palette.border.strong },
        [`&.${outlinedInputClasses.focused}`]: {
          outline: `3px solid ${translucent(theme, 'primary', 0.25)}`,
          borderColor: tokens(theme).palette.primary.main,
        },
        [`&.${outlinedInputClasses.error}`]: { borderColor: tokens(theme).palette.error.main },
        [`&.${outlinedInputClasses.disabled}`]: { backgroundColor: tokens(theme).palette.background.subtle },
        variants: [
          { props: { size: 'small' }, style: { height: '2.25rem' } },
          { props: { size: 'medium' }, style: { height: '2.5rem' } },
          // Multi-line fields grow with their text (the fixed heights above are for one line).
          { props: { multiline: true }, style: { height: 'auto' } },
        ],
      }),
      notchedOutline: { border: 'none' },
    },
  },
  MuiInputAdornment: {
    styleOverrides: {
      root: ({ theme }) => ({ color: tokens(theme).palette.text.secondary }),
    },
  },
  MuiFormLabel: {
    styleOverrides: {
      root: ({ theme }) => ({
        typography: theme.typography.caption,
        marginBottom: 8,
      }),
    },
  },
  MuiFormControl: {
    styleOverrides: {
      root: {
        // Labels sit above the field instead of inside its border.
        [`& .${inputBaseClasses.root}`]: { marginTop: 6 },
        [`& .${inputLabelClasses.root}`]: {
          transform: 'translate(4px, -11px) scale(0.75)',
          [`&.${outlinedInputClasses.focused}`]: { transform: 'translate(4px, -12px) scale(0.75)' },
        },
        [`& .${formHelperTextClasses.root}`]: { marginLeft: 2 },
      },
    },
  },
};
