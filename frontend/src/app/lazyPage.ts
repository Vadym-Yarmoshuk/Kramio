import type * as React from 'react';

/** Loads a page module on demand (React Router `lazy`), so each page is its own chunk. */
export const page = (load: () => Promise<{ default: React.ComponentType }>) => async () => ({
  Component: (await load()).default,
});
