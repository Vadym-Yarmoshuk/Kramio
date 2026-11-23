import { describe, expect, it } from 'vitest';
import type { SidebarNavigationItem } from '../layout/dashboard/DashboardSidebar';
import { buildNavigation, type NavigationSection } from './navigation';
import type { ModuleNavigationItem } from './types';

const sections: NavigationSection[] = [
  { key: 'sales', title: 'Sales', pages: [{ kind: 'page', id: 'orders', title: 'Orders', href: '/orders' }] },
  { key: 'settings', title: 'Settings', pages: [{ kind: 'page', id: 'stores', title: 'Stores', href: '/stores' }] },
];
const t = (key: string) => `t(${key})`;
const allowAll = () => true;

const summary = (items: SidebarNavigationItem[]) =>
  items.map((item) => (item.kind === 'page' ? item.id : item.kind === 'header' ? `# ${item.title}` : '---'));

describe('buildNavigation', () => {
  it('keeps the Core sections when no module adds pages', () => {
    expect(summary(buildNavigation(sections, [], allowAll, t))).toEqual(['# Sales', 'orders', '---', '# Settings', 'stores']);
  });

  it('appends module pages to the section they name and adds new sections at the end', () => {
    const items: ModuleNavigationItem[] = [
      { id: 'billing', titleKey: 'billing.nav', href: '/billing', section: 'settings' },
      { id: 'reports', titleKey: 'reports.nav', href: '/reports', section: 'reports.section' },
    ];

    expect(summary(buildNavigation(sections, items, allowAll, t))).toEqual([
      '# Sales',
      'orders',
      '---',
      '# Settings',
      'stores',
      'billing',
      '---',
      '# t(reports.section)',
      'reports',
    ]);
  });

  it('hides module pages the member may not use, including empty module sections', () => {
    const items: ModuleNavigationItem[] = [
      { id: 'reports', titleKey: 'reports.nav', href: '/reports', section: 'reports.section', permission: 'viewReports' },
    ];

    expect(summary(buildNavigation(sections, items, () => false, t))).toEqual(['# Sales', 'orders', '---', '# Settings', 'stores']);
  });

  it('shows platform-only pages to platform operators only', () => {
    const items: ModuleNavigationItem[] = [
      { id: 'operator', titleKey: 'operator.nav', href: '/operator', section: 'operator.section', platformOnly: true },
    ];

    expect(summary(buildNavigation(sections, items, allowAll, t))).not.toContain('operator');
    expect(summary(buildNavigation(sections, items, allowAll, t, true))).toContain('operator');
  });

  it('translates module labels', () => {
    const items: ModuleNavigationItem[] = [{ id: 'billing', titleKey: 'billing.nav', href: '/billing', section: 'sales' }];
    const page = buildNavigation(sections, items, allowAll, t).find((item) => item.kind === 'page' && item.id === 'billing');

    expect(page).toMatchObject({ title: 't(billing.nav)', href: '/billing' });
  });
});
