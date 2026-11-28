import type { ThemeOptions } from '@mui/material/styles';
import { chartsCustomizations } from './charts';
import { dataGridCustomizations } from './dataGrid';

/** Overrides only the merchant panel needs: tables (MUI X Data Grid) and charts. */
export const panelComponentGroups: Record<string, object> = {
  dataGrid: dataGridCustomizations,
  charts: chartsCustomizations,
};

export const panelComponents = Object.assign({}, ...Object.values(panelComponentGroups)) as ThemeOptions['components'];
