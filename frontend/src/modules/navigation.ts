import type { SidebarNavigationItem } from '../layout/dashboard/DashboardSidebar';
import type { Permission } from '../session/permissions';
import type { CoreSection, ModuleNavigationItem } from './types';

type PageItem = Extract<SidebarNavigationItem, { kind: 'page' }>;

export interface NavigationSection {
  key: CoreSection;
  title: string;
  pages: PageItem[];
}

/**
 * Sidebar items: Core sections with module pages appended to the section they name,
 * then sections that only modules define. Items the member may not use are hidden.
 */
export function buildNavigation(
  sections: NavigationSection[],
  moduleItems: ModuleNavigationItem[],
  can: (permission: Permission) => boolean,
  t: (key: string) => string,
  platformOperator = false,
): SidebarNavigationItem[] {
  const visible = moduleItems.filter(
    (item) => (!item.permission || can(item.permission)) && (!item.platformOnly || platformOperator),
  );
  const toPage = (item: ModuleNavigationItem): PageItem => ({
    kind: 'page',
    id: item.id,
    title: t(item.titleKey),
    href: item.href,
    icon: item.icon,
  });

  const groups: { title: string; pages: PageItem[] }[] = sections.map((section) => ({
    title: section.title,
    pages: [...section.pages, ...visible.filter((item) => item.section === section.key).map(toPage)],
  }));
  const coreKeys = new Set<string>(sections.map((section) => section.key));
  const extraSections = [...new Set(visible.map((item) => item.section).filter((key) => !coreKeys.has(key)))];
  for (const key of extraSections) {
    groups.push({ title: t(key), pages: visible.filter((item) => item.section === key).map(toPage) });
  }

  return groups.flatMap((group, index): SidebarNavigationItem[] => [
    ...(index > 0 ? [{ kind: 'divider' } as const] : []),
    { kind: 'header', title: group.title },
    ...group.pages,
  ]);
}
