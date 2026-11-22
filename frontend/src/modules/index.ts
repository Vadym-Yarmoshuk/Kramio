import { registerModules, registerTranslations } from './registry';
import type { FrontendModule } from './types';

/**
 * Discovers modules in `src/modules/<name>/` at build time. The Core ships with none;
 * the Pro package adds folders here. Import this file once, before the router is built.
 */
const found = import.meta.glob<{ default: FrontendModule }>('./*/index.{ts,tsx}', { eager: true });
const translations = import.meta.glob<{ default: Record<string, unknown> }>('./*/locales/*.json', {
  eager: true,
});

registerTranslations(translations);
registerModules(Object.values(found).map((file) => file.default));

export { defineModule } from './types';
export type { FrontendModule } from './types';
