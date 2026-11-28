// Types for the theme roles that Kramio adds to MUI (module augmentation).
import type * as React from 'react';

declare module '@mui/material/styles' {
  interface TypeBackground {
    /** Quiet fill: placeholders, hovered rows, progress tracks. */
    subtle: string;
  }
  interface PaletteColor {
    /** Soft fill, border and text of chips and alerts in this colour. */
    soft?: string;
    softBorder?: string;
    softText?: string;
  }
  interface SimplePaletteColorOptions {
    soft?: string;
    softBorder?: string;
    softText?: string;
  }
  interface PaletteBorder {
    subtle: string;
    default: string;
    strong: string;
  }
  interface PaletteGradient {
    /** Behind the storefront hero. */
    hero: string;
    /** Behind full-page screens such as sign-in. */
    page: string;
  }
  interface Palette {
    border: PaletteBorder;
    gradient: PaletteGradient;
    baseShadow: string;
  }
  interface PaletteOptions {
    border?: PaletteBorder;
    gradient?: PaletteGradient;
    baseShadow?: string;
  }
  interface TypographyVariants {
    hint: React.CSSProperties;
  }
  interface TypographyVariantsOptions {
    hint?: React.CSSProperties;
  }
}

declare module '@mui/material/Typography' {
  interface TypographyPropsVariantOverrides {
    /** Secondary body text: hints, empty states, details under a value. */
    hint: true;
  }
}
