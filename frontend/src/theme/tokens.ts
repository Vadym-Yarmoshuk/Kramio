/**
 * Raw colour scales of the Kramio theme. This is the only file with colour values: change
 * them here to rebrand. Components never use these scales directly; they use the semantic
 * roles that `colorSchemes.ts` builds from them (text, surfaces, borders, statuses).
 */

/** Pure greys from white (0) to black (1000). The White and Black themes use only these. */
export const neutral = {
  0: 'hsl(0, 0%, 100%)',
  50: 'hsl(0, 0%, 98%)',
  100: 'hsl(0, 0%, 96%)',
  150: 'hsl(0, 0%, 93%)',
  200: 'hsl(0, 0%, 90%)',
  300: 'hsl(0, 0%, 83%)',
  400: 'hsl(0, 0%, 64%)',
  500: 'hsl(0, 0%, 42%)',
  600: 'hsl(0, 0%, 32%)',
  700: 'hsl(0, 0%, 25%)',
  800: 'hsl(0, 0%, 15%)',
  850: 'hsl(0, 0%, 11%)',
  900: 'hsl(0, 0%, 9%)',
  950: 'hsl(0, 0%, 4%)',
  1000: 'hsl(0, 0%, 0%)',
};

// Status colours stay coloured in both themes: black and white alone cannot tell "paid"
// from "cancelled" for every user (WCAG 1.4.1). They are muted to fit the monochrome look.

export const green = {
  50: 'hsl(142, 70%, 96%)',
  200: 'hsl(142, 55%, 80%)',
  400: 'hsl(142, 55%, 55%)',
  600: 'hsl(142, 72%, 29%)',
  700: 'hsl(142, 75%, 22%)',
  800: 'hsl(142, 50%, 20%)',
  900: 'hsl(142, 50%, 9%)',
};

export const red = {
  50: 'hsl(0, 86%, 97%)',
  200: 'hsl(0, 80%, 86%)',
  400: 'hsl(0, 85%, 68%)',
  600: 'hsl(0, 72%, 42%)',
  700: 'hsl(0, 74%, 34%)',
  800: 'hsl(0, 60%, 22%)',
  900: 'hsl(0, 55%, 11%)',
};

export const amber = {
  50: 'hsl(40, 90%, 95%)',
  200: 'hsl(40, 85%, 78%)',
  400: 'hsl(38, 92%, 60%)',
  600: 'hsl(32, 95%, 30%)',
  700: 'hsl(30, 95%, 24%)',
  800: 'hsl(30, 70%, 20%)',
  900: 'hsl(30, 60%, 10%)',
};

/** Translucent layers for hover and selection, so they work on any surface. */
export const overlay = {
  light: { hover: 'hsla(0, 0%, 0%, 0.04)', selected: 'hsla(0, 0%, 0%, 0.08)' },
  dark: { hover: 'hsla(0, 0%, 100%, 0.06)', selected: 'hsla(0, 0%, 100%, 0.12)' },
};

/** The one elevation shadow (cards, menus) of each theme. */
export const elevation = {
  light: 'hsla(0, 0%, 0%, 0.06) 0px 4px 16px 0px, hsla(0, 0%, 0%, 0.06) 0px 8px 16px -5px',
  dark: 'hsla(0, 0%, 0%, 0.8) 0px 4px 16px 0px, hsla(0, 0%, 0%, 0.9) 0px 8px 16px -5px',
};
