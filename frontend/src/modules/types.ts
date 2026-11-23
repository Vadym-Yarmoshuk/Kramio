import type * as React from 'react';
import type { OrganizationRole, Store } from '../api/types';
import type { Permission } from '../session/permissions';

/** Built-in sidebar sections a module can add pages to. */
export type CoreSection = 'sales' | 'catalog' | 'settings';

export interface ModuleRoute {
  /** Path inside the merchant panel, without a leading slash, e.g. `billing`. */
  path: string;
  /** Loads the page on demand, like the Core pages. */
  load: () => Promise<{ default: React.ComponentType }>;
}

export interface ModuleNavigationItem {
  id: string;
  /** Translation key (from the module's locales) for the menu label. */
  titleKey: string;
  href: string;
  icon?: React.ReactNode;
  /** A Core section, or a translation key that becomes a new section header. */
  section: CoreSection | (string & {});
  /** Hide the item from members without this permission. */
  permission?: Permission;
  /** Show the item only to platform operators (Root or the `Admin` group), not to merchants. */
  platformOnly?: boolean;
}

export interface StoreSettingsTabProps {
  store: Store;
  editable: boolean;
}

export interface ModuleStoreSettingsTab {
  /** Unique key; also the `?tab=` value in the URL. */
  key: string;
  labelKey: string;
  component: React.ComponentType<StoreSettingsTabProps>;
}

/**
 * A frontend module (for example a Pro feature). Put it in `src/modules/<name>/index.ts`
 * as the default export; translations go to `src/modules/<name>/locales/<lang>.json`.
 */
export interface FrontendModule {
  id: string;
  routes?: ModuleRoute[];
  navigation?: ModuleNavigationItem[];
  storeSettingsTabs?: ModuleStoreSettingsTab[];
  /** Must mirror the module's backend capabilities (`register_capability`). */
  permissions?: Record<string, readonly OrganizationRole[]>;
}

/** Identity helper that gives modules type checking and autocompletion. */
export function defineModule(module: FrontendModule): FrontendModule {
  return module;
}
