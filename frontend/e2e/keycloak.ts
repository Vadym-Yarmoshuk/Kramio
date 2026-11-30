import { writeFileSync, readFileSync, rmSync, existsSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

/** Keycloak admin REST API helpers for creating and removing the e2e test user. */

const KEYCLOAK_URL = process.env.E2E_KEYCLOAK_URL ?? 'http://localhost:8081';
const REALM = 'commerce-platform';
const STATE_DIR = join(import.meta.dirname, '.state');
const STATE_FILE = join(STATE_DIR, 'user.json');

export interface TestUser {
  id: string;
  email: string;
  password: string;
}

async function adminToken(): Promise<string> {
  const response = await fetch(`${KEYCLOAK_URL}/realms/master/protocol/openid-connect/token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({
      grant_type: 'password',
      client_id: 'admin-cli',
      username: process.env.KEYCLOAK_ADMIN ?? 'admin',
      password: process.env.KEYCLOAK_ADMIN_PASSWORD ?? 'admin-local-only',
    }),
  });
  if (!response.ok) throw new Error(`Keycloak admin login failed: HTTP ${response.status}`);
  return ((await response.json()) as { access_token: string }).access_token;
}

/** A panel user with a verified email and a password only. */
async function createPanelUser(prefix: string): Promise<TestUser> {
  const token = await adminToken();
  const suffix = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  const email = `${prefix}-${suffix}@example.com`;
  const password = `E2e-${suffix}`;
  const response = await fetch(`${KEYCLOAK_URL}/admin/realms/${REALM}/users`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      username: email,
      email,
      emailVerified: true,
      enabled: true,
      firstName: 'E2E',
      lastName: 'Tester',
      requiredActions: [],
      credentials: [{ type: 'password', value: password, temporary: false }],
    }),
  });
  if (response.status !== 201) throw new Error(`Creating the test user failed: HTTP ${response.status}`);
  const id = response.headers.get('Location')?.split('/').pop();
  if (!id) throw new Error('Keycloak did not return the new user ID.');
  return { id, email, password };
}

/** The shared test user (global setup); other tests read it with readTestUser(). */
export async function createTestUser(): Promise<TestUser> {
  const user = await createPanelUser('e2e');
  mkdirSync(STATE_DIR, { recursive: true });
  writeFileSync(STATE_FILE, JSON.stringify(user));
  return user;
}

/** An extra panel user for one test (for example one that sets up two-step verification). */
export async function createMerchant(): Promise<TestUser> {
  return createPanelUser('merchant');
}

export async function deleteMerchant(id: string): Promise<void> {
  const token = await adminToken();
  await fetch(`${KEYCLOAK_URL}/admin/realms/${REALM}/users/${id}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function readTestUser(): TestUser {
  return JSON.parse(readFileSync(STATE_FILE, 'utf8')) as TestUser;
}

export async function deleteTestUser(): Promise<void> {
  if (!existsSync(STATE_FILE)) return;
  const { id } = readTestUser();
  const token = await adminToken();
  await fetch(`${KEYCLOAK_URL}/admin/realms/${REALM}/users/${id}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
  });
  rmSync(STATE_DIR, { recursive: true, force: true });
}

const BUYER_REALM = 'kramio-buyers';

/** A buyer with a verified email in the buyer realm (storefront accounts). */
export async function createBuyer(): Promise<TestUser> {
  const token = await adminToken();
  const suffix = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  const email = `buyer-${suffix}@example.com`;
  const password = `Buyer-${suffix}`;
  const response = await fetch(`${KEYCLOAK_URL}/admin/realms/${BUYER_REALM}/users`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      username: email,
      email,
      emailVerified: true,
      enabled: true,
      firstName: 'Ewa',
      lastName: 'Kupiec',
      requiredActions: [],
      credentials: [{ type: 'password', value: password, temporary: false }],
    }),
  });
  if (response.status !== 201) throw new Error(`Creating the buyer failed: HTTP ${response.status}`);
  const id = response.headers.get('Location')?.split('/').pop();
  if (!id) throw new Error('Keycloak did not return the new buyer ID.');
  return { id, email, password };
}

export async function deleteBuyer(id: string): Promise<void> {
  const token = await adminToken();
  await fetch(`${KEYCLOAK_URL}/admin/realms/${BUYER_REALM}/users/${id}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
  });
}

/** Whether the buyer realm still has this user (false after the buyer deleted the account). */
export async function buyerExists(id: string): Promise<boolean> {
  const token = await adminToken();
  const response = await fetch(`${KEYCLOAK_URL}/admin/realms/${BUYER_REALM}/users/${id}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return response.ok;
}
