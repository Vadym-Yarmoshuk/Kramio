import { api, type ApiOptions } from './client';

/**
 * Adapter for the functions Orval generates in src/api/generated/endpoints: they build a
 * fetch RequestInit, and this sends it through `api()` (session cookie, CSRF token,
 * readable DRF errors).
 */
export async function orvalFetch<T>(url: string, init: RequestInit = {}): Promise<T> {
  const body = typeof init.body === 'string' ? (JSON.parse(init.body) as unknown) : (init.body ?? undefined);
  return api<T>(url, {
    method: (init.method ?? 'GET').toUpperCase() as ApiOptions['method'],
    body,
    signal: init.signal ?? undefined,
  });
}

export default orvalFetch;
