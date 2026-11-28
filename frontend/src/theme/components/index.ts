import type { ThemeOptions } from '@mui/material/styles';
import { dataDisplayCustomizations } from './dataDisplay';
import { feedbackCustomizations } from './feedback';
import { inputsCustomizations } from './inputs';
import { navigationCustomizations } from './navigation';
import { surfacesCustomizations } from './surfaces';

/**
 * Component overrides by area, shared by the panel and the storefront. A component may
 * appear in only one area (see theme.test.ts). Data Grid and chart overrides are in
 * panel.ts, so the storefront bundle does not include those packages.
 */
export const componentGroups: Record<string, object> = {
  inputs: inputsCustomizations,
  navigation: navigationCustomizations,
  dataDisplay: dataDisplayCustomizations,
  feedback: feedbackCustomizations,
  surfaces: surfacesCustomizations,
};

// A later group replaces a component of an earlier one completely, so theme.test.ts fails
// when two groups define the same component.
export const components = Object.assign({}, ...Object.values(componentGroups)) as ThemeOptions['components'];
