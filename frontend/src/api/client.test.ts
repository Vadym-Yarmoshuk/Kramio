import { describe, expect, it, vi } from 'vitest';
import { ApiError, TWO_FACTOR_REQUIRED_EVENT, api, errorMessage, withQuery } from './client';

function jsonResponse(status: number, body: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('errorMessage', () => {
  it('returns the DRF detail message', () => {
    expect(errorMessage({ detail: 'Not found.' }, 'fallback')).toBe('Not found.');
  });

  it('prefixes field errors with a readable field name', () => {
    expect(errorMessage({ store_id: ['Select a store.'], non_field_errors: ['Bad input.'] }, 'x')).toBe(
      'store id: Select a store. · Bad input.',
    );
  });

  it('uses the fallback when the payload has no message', () => {
    expect(errorMessage(null, 'HTTP 500')).toBe('HTTP 500');
  });
});

describe('withQuery', () => {
  it('skips empty values and encodes the rest', () => {
    expect(withQuery('/api/v1/orders/', { search: 'a b', page: 2, status: '', store_id: null })).toBe(
      '/api/v1/orders/?search=a+b&page=2',
    );
  });

  it('returns the path unchanged without parameters', () => {
    expect(withQuery('/api/v1/orders/', {})).toBe('/api/v1/orders/');
  });
});

describe('api', () => {
  it('does not send a CSRF token on safe methods', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(200, { ok: true }));
    vi.stubGlobal('fetch', fetchMock);

    await expect(api('/api/v1/stores/')).resolves.toEqual({ ok: true });

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe('GET');
    expect(init.credentials).toBe('same-origin');
    expect(init.headers).not.toHaveProperty('X-CSRFToken');
  });

  it('sends the CSRF token from the cookie on unsafe methods', async () => {
    document.cookie = 'csrftoken=token-from-cookie; path=/';
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(201, { id: '1' }));
    vi.stubGlobal('fetch', fetchMock);

    await api('/api/v1/stores/', { method: 'POST', body: { name: 'Shop' } });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.headers).toMatchObject({ 'X-CSRFToken': 'token-from-cookie', 'Content-Type': 'application/json' });
    expect(init.body).toBe(JSON.stringify({ name: 'Shop' }));
  });

  it('fetches a CSRF token first when the cookie is missing', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(200, { csrfToken: 'fresh-token' }))
      .mockResolvedValueOnce(jsonResponse(204, undefined));
    vi.stubGlobal('fetch', fetchMock);

    await expect(api('/api/v1/identity/auth/logout/', { method: 'POST' })).resolves.toBeUndefined();

    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/identity/auth/csrf/');
    expect((fetchMock.mock.calls[1][1] as RequestInit).headers).toMatchObject({ 'X-CSRFToken': 'fresh-token' });
  });

  it('throws ApiError with the status and a readable message', async () => {
    vi.stubGlobal('fetch', vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(409, { detail: 'Sold out.' })));

    const error = await api('/api/v1/storefront/cart/items/').catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, message: 'Sold out.', payload: { detail: 'Sold out.' } });
  });

  it('announces a missing second factor and keeps the code out of the message', async () => {
    const detail = 'This organization requires two-step verification.';
    vi.stubGlobal('fetch', vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(403, { detail, code: 'two_factor_required' })));
    const listener = vi.fn<() => void>();
    window.addEventListener(TWO_FACTOR_REQUIRED_EVENT, listener);

    const error = await api('/api/v1/stores/').catch((caught: unknown) => caught);

    window.removeEventListener(TWO_FACTOR_REQUIRED_EVENT, listener);
    expect(listener).toHaveBeenCalledTimes(1);
    expect(error).toMatchObject({ status: 403, message: detail });
  });

  it('does not announce other 403 errors', async () => {
    vi.stubGlobal('fetch', vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(403, { detail: 'No.' })));
    const listener = vi.fn<() => void>();
    window.addEventListener(TWO_FACTOR_REQUIRED_EVENT, listener);

    await api('/api/v1/stores/').catch(() => undefined);

    window.removeEventListener(TWO_FACTOR_REQUIRED_EVENT, listener);
    expect(listener).not.toHaveBeenCalled();
  });
});
