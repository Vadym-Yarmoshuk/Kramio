import * as React from 'react';
import { ThemeProvider, createTheme, enhanceHighContrast, type ThemeOptions } from '@mui/material/styles';
import { deepmerge } from '@mui/utils';
import './augmentation';
import { colorSchemes } from './colorSchemes';
import { components } from './components';
import { shadows, shape, typography } from './primitives';
import { COLOR_SCHEME_ATTRIBUTE, CSS_VAR_PREFIX } from './utils';

/** Theme options without locales: the White and Black colour schemes and all overrides. */
export const themeOptions: ThemeOptions = {
  cssVariables: { colorSchemeSelector: COLOR_SCHEME_ATTRIBUTE, cssVarPrefix: CSS_VAR_PREFIX },
  colorSchemes,
  typography,
  shadows,
  shape,
  components,
};

/**
 * The app theme. `extraComponents` adds overrides one app needs (the panel: Data Grid and
 * charts); `locales` are MUI locale objects for translated built-in texts.
 */
export function createAppTheme(locales: object[] = [], extraComponents: ThemeOptions['components'] = {}) {
  // Locales are merged into one options object: passing extra arguments to createTheme()
  // is deprecated in MUI v9. enhanceHighContrast adds Windows High Contrast (forced colours).
  const base = { ...themeOptions, components: { ...themeOptions.components, ...extraComponents } };
  const options = [base, ...locales].reduce((merged, next) => deepmerge(merged, next)) as ThemeOptions;
  return enhanceHighContrast(createTheme(options));
}

interface AppThemeProps {
  children: React.ReactNode;
  locales?: object[];
  extraComponents?: ThemeOptions['components'];
}

export default function AppTheme({ children, locales = [], extraComponents }: AppThemeProps) {
  const theme = React.useMemo(() => createAppTheme(locales, extraComponents), [locales, extraComponents]);
  return (
    <ThemeProvider theme={theme} disableTransitionOnChange>
      {children}
    </ThemeProvider>
  );
}
