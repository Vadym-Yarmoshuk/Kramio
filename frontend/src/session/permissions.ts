import type { OrganizationRole } from '../api/types';

/**
 * UI permissions. They mirror the role checks in the Django API, which stays the
 * source of truth: hiding a button never replaces a server-side check.
 */
const RULES = {
  manageCatalog: ['owner', 'admin', 'manager'],
  manageStores: ['owner', 'admin', 'manager'],
  manageOrders: ['owner', 'admin', 'manager', 'sales'],
  manageCustomers: ['owner', 'admin', 'manager', 'sales'],
  adjustStock: ['owner', 'admin', 'manager', 'warehouse'],
  manageWarehouses: ['owner', 'admin', 'manager'],
  recordPayments: ['owner', 'admin', 'manager', 'accountant'],
  manageMembers: ['owner', 'admin'],
} as const satisfies Record<string, readonly OrganizationRole[]>;

export type Permission = keyof typeof RULES;

export function can(role: OrganizationRole | undefined, permission: Permission): boolean {
  return !!role && (RULES[permission] as readonly OrganizationRole[]).includes(role);
}
