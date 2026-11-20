import { createTestUser } from './keycloak';

export default async function globalSetup(): Promise<void> {
  await createTestUser();
}
