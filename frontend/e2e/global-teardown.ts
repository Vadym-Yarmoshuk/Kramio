import { deleteTestUser } from './keycloak';

export default async function globalTeardown(): Promise<void> {
  await deleteTestUser();
}
