import type { OrganizationRole } from '../api/types';

/**
 * UI permissions. They mirror the role capabilities in the Django API
 * (backend/apps/tenancy/capabilities.py), which stays the source of truth: hiding a
 * button never replaces a server-side check.
 */
const CORE_RULES = {
  manageCatalog: ['owner', 'admin', 'manager'],
  manageStores: ['owner', 'admin', 'manager'],
  manageOrders: ['owner', 'admin', 'manager', 'sales'],
  manageCustomers: ['owner', 'admin', 'manager', 'sales'],
  adjustStock: ['owner', 'admin', 'manager', 'warehouse'],
  manageWarehouses: ['owner', 'admin', 'manager'],
  recordPayments: ['owner', 'admin', 'manager', 'accountant'],
  manageMembers: ['owner', 'admin'],
  viewReports: ['owner', 'admin', 'manager', 'accountant'],
} as const satisfies Record<string, readonly OrganizationRole[]>;

export type CorePermission = keyof typeof CORE_RULES;
/** A core permission, or one registered by a module (see src/modules). */
export type Permission = CorePermission | (string & {});

const rules = new Map<string, readonly OrganizationRole[]>(Object.entries(CORE_RULES));

/** Registers a module permission; it must mirror a backend `register_capability`. */
export function registerPermission(name: string, roles: readonly OrganizationRole[]): void {
  const existing = rules.get(name);
  if (existing && existing.toSorted().join() !== roles.toSorted().join()) {
    throw new Error(`Permission "${name}" is already registered with other roles.`);
  }
  rules.set(name, roles);
}

export function can(role: OrganizationRole | undefined, permission: Permission): boolean {
  const allowed = rules.get(permission);
  if (!allowed) {
    if (import.meta.env.DEV) console.warn(`Unknown permission "${permission}"`);
    return false;
  }
  return !!role && allowed.includes(role);
}
