import i18n from '../i18n';
import { registerPermission } from '../session/permissions';
import type {
  CoreSection,
  FrontendModule,
  ModuleNavigationItem,
  ModuleRoute,
  ModuleStoreSettingsTab,
} from './types';

/**
 * Registry of frontend modules. Modules are discovered from `src/modules/<name>/index.ts`
 * at build time, so adding a module never requires editing Core files.
 */

const CORE_PATHS = new Set([
  'orders',
  'products',
  'categories',
  'inventory',
  'customers',
  'stores',
  'organization',
  'invite',
]);
const CORE_TABS = new Set(['general', 'branding', 'attributes', 'checkout', 'shipping', 'discounts', 'invoices']);
export const CORE_SECTIONS: readonly CoreSection[] = ['sales', 'catalog', 'settings'];

const modules: FrontendModule[] = [];

function firstSegment(path: string): string {
  return path.replace(/^\/+/, '').split('/')[0];
}

/** Validates and adds modules. Throws on IDs, paths or tab keys used twice. */
export function registerModules(candidates: FrontendModule[]): void {
  for (const module of candidates) {
    if (modules.some((existing) => existing.id === module.id)) {
      throw new Error(`Module "${module.id}" is registered twice.`);
    }
    const usedPaths = new Set([...CORE_PATHS, ...modules.flatMap((m) => (m.routes ?? []).map((r) => firstSegment(r.path)))]);
    for (const route of module.routes ?? []) {
      if (usedPaths.has(firstSegment(route.path))) {
        throw new Error(`Module "${module.id}": route "${route.path}" is already used.`);
      }
    }
    const usedTabs = new Set([...CORE_TABS, ...modules.flatMap((m) => (m.storeSettingsTabs ?? []).map((t) => t.key))]);
    for (const tab of module.storeSettingsTabs ?? []) {
      if (usedTabs.has(tab.key)) {
        throw new Error(`Module "${module.id}": store settings tab "${tab.key}" is already used.`);
      }
    }
    for (const [name, roles] of Object.entries(module.permissions ?? {})) {
      registerPermission(name, roles);
    }
    modules.push(module);
  }
}

/** Adds module translations (`locales/<lang>.json`) without overwriting Core keys. */
export function registerTranslations(files: Record<string, { default: Record<string, unknown> }>): void {
  for (const [path, file] of Object.entries(files)) {
    const language = /\/locales\/([a-z]{2})\.json$/.exec(path)?.[1];
    if (language) i18n.addResourceBundle(language, 'translation', file.default, true, false);
  }
}

export function registeredModules(): readonly FrontendModule[] {
  return modules;
}

export function moduleRoutes(): ModuleRoute[] {
  return modules.flatMap((module) => module.routes ?? []);
}

export function moduleNavigation(): ModuleNavigationItem[] {
  return modules.flatMap((module) => module.navigation ?? []);
}

export function moduleStoreSettingsTabs(): ModuleStoreSettingsTab[] {
  return modules.flatMap((module) => module.storeSettingsTabs ?? []);
}

/** Test helper: forget registered modules. */
export function resetModulesForTests(): void {
  modules.length = 0;
}
