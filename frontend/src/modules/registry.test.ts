import { afterEach, describe, expect, it } from 'vitest';
import i18n from '../i18n';
import { can } from '../session/permissions';
import {
  moduleNavigation,
  moduleRoutes,
  moduleStoreSettingsTabs,
  registerModules,
  registerTranslations,
  resetModulesForTests,
} from './registry';
import { defineModule } from './types';

const Empty = () => null;
const load = () => Promise.resolve({ default: Empty });

const billing = defineModule({
  id: 'billing',
  routes: [{ path: 'billing', load }],
  navigation: [{ id: 'billing', titleKey: 'billing.nav', href: '/billing', section: 'settings', permission: 'manageBilling' }],
  storeSettingsTabs: [{ key: 'taxes', labelKey: 'billing.taxes', component: Empty }],
  permissions: { manageBilling: ['owner'] },
});

afterEach(() => resetModulesForTests());

describe('registerModules', () => {
  it('exposes routes, navigation and store settings tabs', () => {
    registerModules([billing]);

    expect(moduleRoutes().map((route) => route.path)).toEqual(['billing']);
    expect(moduleNavigation().map((item) => item.id)).toEqual(['billing']);
    expect(moduleStoreSettingsTabs().map((tab) => tab.key)).toEqual(['taxes']);
  });

  it('registers module permissions for role checks', () => {
    registerModules([billing]);

    expect(can('owner', 'manageBilling')).toBe(true);
    expect(can('admin', 'manageBilling')).toBe(false);
  });

  it('rejects a module registered twice', () => {
    registerModules([billing]);
    expect(() => registerModules([billing])).toThrow(/registered twice/);
  });

  it('rejects a route that would hide a Core page', () => {
    const shadow = defineModule({ id: 'shadow', routes: [{ path: 'orders/new', load }] });
    expect(() => registerModules([shadow])).toThrow(/"orders\/new" is already used/);
  });

  it('rejects a store settings tab that already exists', () => {
    const clash = defineModule({ id: 'clash', storeSettingsTabs: [{ key: 'shipping', labelKey: 'x', component: Empty }] });
    expect(() => registerModules([clash])).toThrow(/tab "shipping" is already used/);
  });

  it('rejects a permission that conflicts with a Core one', () => {
    const conflict = defineModule({ id: 'conflict', permissions: { manageStores: ['owner'] } });
    expect(() => registerModules([conflict])).toThrow(/already registered/);
  });
});

describe('registerTranslations', () => {
  it('adds module strings without replacing Core strings', () => {
    registerTranslations({
      './billing/locales/en.json': { default: { billing: { nav: 'Billing' }, nav: { orders: 'Hijacked' } } },
    });

    expect(i18n.t('billing.nav')).toBe('Billing');
    expect(i18n.t('nav.orders')).toBe('Orders');
  });
});
