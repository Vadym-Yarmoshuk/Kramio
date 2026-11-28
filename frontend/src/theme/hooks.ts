import { useColorScheme, useTheme } from '@mui/material/styles';

/**
 * Palette of the active colour scheme, for places that need real colour values instead of
 * CSS variables, such as chart series (SVG attributes cannot read CSS variables).
 *
 * With CSS variables, MUI does not re-render on a scheme change, so `theme.palette` always
 * holds the default (White) scheme; this hook reads the active one.
 */
export function useActivePalette() {
  const theme = useTheme();
  const { mode, systemMode } = useColorScheme();
  const scheme = (mode === 'system' ? systemMode : mode) ?? 'light';
  return theme.colorSchemes[scheme]?.palette ?? theme.palette;
}

/** Colours for chart series: the main line and trends up, down and flat. */
export function useSeriesColors() {
  const palette = useActivePalette();
  return {
    primary: palette.primary.main,
    up: palette.success.main,
    down: palette.error.main,
    neutral: palette.text.disabled,
  };
}
