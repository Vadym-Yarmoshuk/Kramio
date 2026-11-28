// MUI X Charts (adapted from the MUI dashboard template, MIT).
import type { Theme } from '@mui/material/styles';
import { axisClasses, chartsGridClasses, legendClasses } from '@mui/x-charts';
import type { ChartsComponents } from '@mui/x-charts/themeAugmentation';
import { tokens } from '../utils';

export const chartsCustomizations: ChartsComponents<Theme> = {
  MuiChartsAxis: {
    styleOverrides: {
      root: ({ theme }) => ({
        [`& .${axisClasses.line}, & .${axisClasses.tick}`]: { stroke: tokens(theme).palette.border.default },
        [`& .${axisClasses.tickLabel}`]: { fill: tokens(theme).palette.text.secondary, fontWeight: 500 },
      }),
    },
  },
  MuiChartsTooltip: {
    styleOverrides: {
      mark: ({ theme }) => ({
        ry: 6,
        boxShadow: 'none',
        border: '1px solid',
        borderColor: tokens(theme).palette.divider,
      }),
      table: ({ theme }) => ({
        border: '1px solid',
        borderColor: tokens(theme).palette.divider,
        borderRadius: theme.shape.borderRadius,
        background: tokens(theme).palette.background.default,
      }),
    },
  },
  MuiChartsLegend: {
    styleOverrides: {
      root: {
        [`& .${legendClasses.mark}`]: { ry: 6 },
      },
    },
  },
  MuiChartsGrid: {
    styleOverrides: {
      root: ({ theme }) => ({
        [`& .${chartsGridClasses.line}`]: {
          stroke: tokens(theme).palette.border.subtle,
          strokeDasharray: '4 2',
          strokeWidth: 0.8,
        },
      }),
    },
  },
};
