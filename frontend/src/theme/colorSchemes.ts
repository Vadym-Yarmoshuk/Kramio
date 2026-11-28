/**
 * The White and Black themes as MUI colour schemes (`light` = White, `dark` = Black).
 *
 * Each scheme maps the raw scales from tokens.ts to roles: text, surfaces, borders and
 * statuses. Components and pages use only these roles, so they need no light/dark branches:
 * MUI writes every role as a CSS variable and switches the values with the scheme.
 */
import { amber, elevation, green, neutral, overlay, red } from './tokens';

const grey = {
  50: neutral[50],
  100: neutral[100],
  200: neutral[200],
  300: neutral[300],
  400: neutral[400],
  500: neutral[500],
  600: neutral[600],
  700: neutral[700],
  800: neutral[800],
  900: neutral[900],
};

type Scale = typeof green;

/** A status colour: `main` for icons and buttons, `soft*` for chips and alerts. */
const status = (scale: Scale, scheme: 'light' | 'dark') =>
  scheme === 'light'
    ? {
        main: scale[600],
        light: scale[400],
        dark: scale[700],
        contrastText: neutral[0],
        soft: scale[50],
        softBorder: scale[200],
        softText: scale[700],
      }
    : {
        main: scale[400],
        light: scale[200],
        dark: scale[600],
        contrastText: neutral[1000],
        soft: scale[900],
        softBorder: scale[800],
        softText: scale[400],
      };

export const colorSchemes = {
  light: {
    palette: {
      primary: { main: neutral[950], light: neutral[700], dark: neutral[1000], contrastText: neutral[0] },
      secondary: { main: neutral[600], light: neutral[400], dark: neutral[800], contrastText: neutral[0] },
      info: {
        main: neutral[700],
        light: neutral[500],
        dark: neutral[900],
        contrastText: neutral[0],
        soft: neutral[100],
        softBorder: neutral[200],
        softText: neutral[800],
      },
      success: status(green, 'light'),
      warning: status(amber, 'light'),
      error: status(red, 'light'),
      grey,
      divider: neutral[200],
      background: { default: neutral[0], paper: neutral[50], subtle: neutral[100] },
      border: { subtle: neutral[150], default: neutral[200], strong: neutral[400] },
      text: { primary: neutral[950], secondary: neutral[500], disabled: neutral[400] },
      action: { hover: overlay.light.hover, selected: overlay.light.selected },
      gradient: {
        hero: `radial-gradient(ellipse 80% 50% at 50% -20%, ${neutral[150]}, transparent)`,
        page: `radial-gradient(ellipse at 50% 50%, ${neutral[50]}, ${neutral[0]})`,
      },
      baseShadow: elevation.light,
    },
  },
  dark: {
    palette: {
      primary: { main: neutral[50], light: neutral[0], dark: neutral[300], contrastText: neutral[1000] },
      secondary: { main: neutral[400], light: neutral[300], dark: neutral[600], contrastText: neutral[1000] },
      info: {
        main: neutral[300],
        light: neutral[150],
        dark: neutral[500],
        contrastText: neutral[1000],
        soft: neutral[850],
        softBorder: neutral[700],
        softText: neutral[200],
      },
      success: status(green, 'dark'),
      warning: status(amber, 'dark'),
      error: status(red, 'dark'),
      grey,
      divider: neutral[800],
      background: { default: neutral[1000], paper: neutral[950], subtle: neutral[850] },
      border: { subtle: neutral[850], default: neutral[800], strong: neutral[600] },
      text: { primary: neutral[50], secondary: neutral[400], disabled: neutral[600] },
      action: { hover: overlay.dark.hover, selected: overlay.dark.selected },
      gradient: {
        hero: `radial-gradient(ellipse 80% 50% at 50% -20%, ${neutral[800]}, transparent)`,
        page: `radial-gradient(ellipse at 50% 50%, ${neutral[900]}, ${neutral[1000]})`,
      },
      baseShadow: elevation.dark,
    },
  },
};
