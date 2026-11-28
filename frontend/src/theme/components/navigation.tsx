// Menus, links, tabs, steppers and app bars (adapted from the MUI shared-theme template, MIT).
import * as React from 'react';
import type { Components, Theme } from '@mui/material/styles';
import type { SvgIconProps } from '@mui/material/SvgIcon';
import { breadcrumbsClasses } from '@mui/material/Breadcrumbs';
import { buttonBaseClasses } from '@mui/material/ButtonBase';
import { dividerClasses } from '@mui/material/Divider';
import { listItemButtonClasses } from '@mui/material/ListItemButton';
import { listSubheaderClasses } from '@mui/material/ListSubheader';
import { menuItemClasses } from '@mui/material/MenuItem';
import { selectClasses } from '@mui/material/Select';
import { tabClasses } from '@mui/material/Tab';
import { typographyClasses } from '@mui/material/Typography';
import UnfoldMoreRoundedIcon from '@mui/icons-material/UnfoldMoreRounded';
import { focusRing, tokens } from '../utils';

export const navigationCustomizations: Components<Theme> = {
  MuiAppBar: {
    styleOverrides: {
      root: ({ theme }) => ({
        boxShadow: 'none',
        variants: [
          {
            // The merchant panel header: page colour with a line under it.
            props: { color: 'inherit' },
            style: {
              backgroundColor: tokens(theme).palette.background.default,
              borderBottom: '1px solid',
              borderColor: tokens(theme).palette.divider,
            },
          },
        ],
      }),
    },
  },
  MuiMenuItem: {
    styleOverrides: {
      root: ({ theme }) => ({
        borderRadius: tokens(theme).shape.borderRadius,
        padding: '6px 8px',
        [`&.${menuItemClasses.focusVisible}`]: { backgroundColor: 'transparent' },
        [`&.${menuItemClasses.selected}`]: {
          backgroundColor: tokens(theme).palette.action.selected,
          [`&.${menuItemClasses.focusVisible}`]: { backgroundColor: tokens(theme).palette.action.selected },
        },
      }),
    },
  },
  MuiMenu: {
    styleOverrides: {
      list: {
        gap: '0px',
        [`&.${dividerClasses.root}`]: { margin: '0 -8px' },
      },
      paper: ({ theme }) => ({
        marginTop: '4px',
        borderRadius: tokens(theme).shape.borderRadius,
        border: '1px solid',
        borderColor: tokens(theme).palette.divider,
        backgroundImage: 'none',
        backgroundColor: tokens(theme).palette.background.default,
        boxShadow: tokens(theme).palette.baseShadow,
        [`& .${buttonBaseClasses.root}`]: {
          '&.Mui-selected': { backgroundColor: tokens(theme).palette.action.selected },
        },
      }),
    },
  },
  MuiSelect: {
    defaultProps: {
      IconComponent: React.forwardRef<SVGSVGElement, SvgIconProps>((props, ref) => (
        <UnfoldMoreRoundedIcon fontSize="small" {...props} ref={ref} />
      )),
    },
    styleOverrides: {
      root: ({ theme }) => ({
        borderRadius: tokens(theme).shape.borderRadius,
        border: '1px solid',
        borderColor: tokens(theme).palette.border.default,
        backgroundColor: tokens(theme).palette.background.default,
        '&:hover': { borderColor: tokens(theme).palette.border.strong },
        [`&.${selectClasses.focused}`]: { outlineOffset: 0, borderColor: tokens(theme).palette.primary.main },
        '&:before, &:after': { display: 'none' },
      }),
      select: { display: 'flex', alignItems: 'center' },
    },
  },
  MuiLink: {
    defaultProps: {
      underline: 'none',
    },
    styleOverrides: {
      root: ({ theme }) => ({
        color: tokens(theme).palette.text.primary,
        fontWeight: 500,
        position: 'relative',
        textDecoration: 'none',
        width: 'fit-content',
        '&::before': {
          content: '""',
          position: 'absolute',
          width: '100%',
          height: '1px',
          bottom: 0,
          left: 0,
          backgroundColor: tokens(theme).palette.text.secondary,
          opacity: 0.3,
          transition: 'width 0.3s ease, opacity 0.3s ease',
        },
        '&:hover::before': { width: 0 },
        '&:focus-visible': { ...focusRing(theme, '4px'), borderRadius: '2px' },
      }),
    },
  },
  MuiBreadcrumbs: {
    styleOverrides: {
      root: ({ theme }) => ({
        [`& .${breadcrumbsClasses.separator}`]: { color: tokens(theme).palette.action.disabled, margin: 1 },
        [`& .${breadcrumbsClasses.ol}`]: { alignItems: 'center' },
      }),
    },
  },
  MuiDrawer: {
    styleOverrides: {
      paper: ({ theme }) => ({
        backgroundColor: tokens(theme).palette.background.default,
      }),
      root: ({ theme }) => ({
        [`& .${listSubheaderClasses.root}`]: { lineHeight: 3 },
        [`& .${listItemButtonClasses.root}`]: {
          '&.Mui-selected': {
            [`& .${typographyClasses.root}`]: { color: tokens(theme).palette.text.primary },
          },
        },
      }),
    },
  },
  MuiPaginationItem: {
    styleOverrides: {
      root: ({ theme }) => ({
        '&.Mui-selected': {
          color: tokens(theme).palette.primary.contrastText,
          backgroundColor: tokens(theme).palette.primary.main,
        },
      }),
    },
  },
  MuiTabs: {
    styleOverrides: {
      root: { minHeight: 'fit-content' },
      indicator: ({ theme }) => ({ backgroundColor: tokens(theme).palette.primary.main }),
    },
  },
  MuiTab: {
    styleOverrides: {
      root: ({ theme }) => ({
        padding: '6px 8px',
        marginBottom: '8px',
        textTransform: 'none',
        minWidth: 'fit-content',
        minHeight: 'fit-content',
        color: tokens(theme).palette.text.secondary,
        borderRadius: tokens(theme).shape.borderRadius,
        border: '1px solid',
        borderColor: 'transparent',
        ':hover': {
          color: tokens(theme).palette.text.primary,
          backgroundColor: tokens(theme).palette.action.hover,
          borderColor: tokens(theme).palette.border.subtle,
        },
        [`&.${tabClasses.selected}`]: { color: tokens(theme).palette.text.primary },
      }),
    },
  },
  MuiStepConnector: {
    styleOverrides: {
      line: ({ theme }) => ({
        borderTop: '1px solid',
        borderColor: tokens(theme).palette.divider,
        flex: 1,
        borderRadius: '99px',
      }),
    },
  },
  MuiStepIcon: {
    styleOverrides: {
      root: ({ theme }) => ({
        color: 'transparent',
        border: '1px solid',
        borderColor: tokens(theme).palette.border.strong,
        width: 12,
        height: 12,
        borderRadius: '50%',
        '& text': { display: 'none' },
        '&.Mui-active': { border: 'none', color: tokens(theme).palette.primary.main },
        '&.Mui-completed': { border: 'none', color: tokens(theme).palette.success.main },
        variants: [{ props: { completed: true }, style: { width: 12, height: 12 } }],
      }),
    },
  },
  MuiStepLabel: {
    styleOverrides: {
      label: {
        '&.Mui-completed': { opacity: 0.6 },
      },
    },
  },
};
