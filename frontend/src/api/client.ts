/**
 * Minimal fetch wrapper for the Django API.
 *
 * - Sends the session cookie (same origin) and the CSRF token on unsafe methods.
 * - Turns DRF error payloads into one readable message.
 * - Throws ApiError so React Query and forms can show it.
 */

export class ApiError extends Error {
  readonly status: number;
  readonly payload: unknown;

  constructor(status: number, message: string, payload: unknown) {
    super(message);
    this.status = status;
    this.payload = payload;
  }
}

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS']);

/**
 * Sent on `window` when the organization requires two-step verification that this
 * session did not use (plan U2.14). The panel then reloads the session and shows the
 * setup page.
 */
export const TWO_FACTOR_REQUIRED_EVENT = 'kramio:two-factor-required';

function readCookie(name: string): string {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : '';
}

async function csrfToken(): Promise<string> {
  const fromCookie = readCookie('csrftoken');
  if (fromCookie) return fromCookie;
  // The endpoint sets the cookie and also returns the token.
  const response = await fetch('/api/v1/identity/auth/csrf/', { credentials: 'same-origin' });
  const payload = (await response.json()) as { csrfToken: string };
  return payload.csrfToken;
}

/** Flattens `{"detail": "..."}`, `{"field": ["..."]}` and nested DRF errors. */
export function errorMessage(payload: unknown, fallback: string): string {
  const messages: string[] = [];
  const collect = (value: unknown, prefix = '') => {
    if (typeof value === 'string') messages.push(prefix ? `${prefix}: ${value}` : value);
    else if (Array.isArray(value)) value.forEach((item) => collect(item, prefix));
    else if (value && typeof value === 'object') {
      Object.entries(value).forEach(([key, item]) => {
        // A machine-readable error code next to `detail` (field errors are always lists).
        if (key === 'code' && typeof item === 'string') return;
        collect(item, key === 'detail' || key === 'non_field_errors' ? prefix : key.replace(/_/g, ' '));
      });
    }
  };
  collect(payload);
  return messages.join(' · ') || fallback;
}

export interface ApiOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

export async function api<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const method = options.method ?? 'GET';
  const headers: Record<string, string> = { Accept: 'application/json', ...options.headers };
  let body: BodyInit | undefined;
  if (options.body instanceof FormData) {
    body = options.body;
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(options.body);
  }
  if (!SAFE_METHODS.has(method)) headers['X-CSRFToken'] = await csrfToken();

  const response = await fetch(path, {
    method,
    headers,
    body,
    credentials: 'same-origin',
    signal: options.signal,
  });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let payload: unknown = null;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = text;
  }
  if (!response.ok) {
    if (response.status === 403 && (payload as { code?: unknown } | null)?.code === 'two_factor_required') {
      window.dispatchEvent(new Event(TWO_FACTOR_REQUIRED_EVENT));
    }
    throw new ApiError(response.status, errorMessage(payload, `HTTP ${response.status}`), payload);
  }
  return payload as T;
}

export function withQuery(path: string, params: Record<string, string | number | undefined | null>) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value));
  });
  const encoded = query.toString();
  return encoded ? `${path}?${encoded}` : path;
}
