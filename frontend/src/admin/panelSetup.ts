import { enUS as gridEn, plPL as gridPl } from '@mui/x-data-grid/locales';
import type { LanguageCode } from '../i18n';
import { panelComponents } from '../theme/components/panel';

/**
 * What only the merchant panel adds to the shared app setup: Data Grid and chart theme
 * overrides and Data Grid texts. The storefront does not import this file, so its bundle
 * stays without those packages (checked by `npm run bundle:check`).
 */
export const panelSetup = {
  extraComponents: panelComponents,
  locales: { en: [gridEn], pl: [gridPl] } satisfies Record<LanguageCode, object[]>,
};
