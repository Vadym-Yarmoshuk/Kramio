import { describe, expect, it } from 'vitest';
import type { OrganizationRole } from '../api/types';
import { can, type Permission } from './permissions';

// Mirrors the role checks in the Django API. If this table changes, the backend
// permission tests (backend/apps/organizations/tests) must change too.
const EXPECTED: Record<Permission, OrganizationRole[]> = {
  manageCatalog: ['owner', 'admin', 'manager'],
  manageStores: ['owner', 'admin', 'manager'],
  manageOrders: ['owner', 'admin', 'manager', 'sales'],
  manageCustomers: ['owner', 'admin', 'manager', 'sales'],
  adjustStock: ['owner', 'admin', 'manager', 'warehouse'],
  manageWarehouses: ['owner', 'admin', 'manager'],
  recordPayments: ['owner', 'admin', 'manager', 'accountant'],
  manageMembers: ['owner', 'admin'],
  viewReports: ['owner', 'admin', 'manager', 'accountant'],
};

const ROLES: OrganizationRole[] = ['owner', 'admin', 'manager', 'sales', 'warehouse', 'accountant', 'viewer'];

describe('can', () => {
  for (const [permission, allowed] of Object.entries(EXPECTED) as [Permission, OrganizationRole[]][]) {
    it(`grants ${permission} only to ${allowed.join(', ')}`, () => {
      for (const role of ROLES) {
        expect(can(role, permission), `${role} → ${permission}`).toBe(allowed.includes(role));
      }
    });
  }

  it('denies everything without a role', () => {
    expect(can(undefined, 'manageCatalog')).toBe(false);
  });

  it('never lets a viewer change data', () => {
    for (const permission of Object.keys(EXPECTED) as Permission[]) {
      expect(can('viewer', permission)).toBe(false);
    }
  });
});
