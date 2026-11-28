import type { ThemeOptions } from '@mui/material/styles';
import { chartsCustomizations } from './charts';
import { dataDisplayCustomizations } from './dataDisplay';
import { dataGridCustomizations } from './dataGrid';
import { feedbackCustomizations } from './feedback';
import { inputsCustomizations } from './inputs';
import { navigationCustomizations } from './navigation';
import { surfacesCustomizations } from './surfaces';

/** Component overrides by area. A component may appear in only one area (see the test). */
export const componentGroups: Record<string, object> = {
  inputs: inputsCustomizations,
  navigation: navigationCustomizations,
  dataDisplay: dataDisplayCustomizations,
  feedback: feedbackCustomizations,
  surfaces: surfacesCustomizations,
  dataGrid: dataGridCustomizations,
  charts: chartsCustomizations,
};

// A later group replaces a component of an earlier one completely, so theme.test.ts fails
// when two groups define the same component.
export const components = Object.assign({}, ...Object.values(componentGroups)) as ThemeOptions['components'];
