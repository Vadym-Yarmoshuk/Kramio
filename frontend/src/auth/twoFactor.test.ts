import { describe, expect, it } from 'vitest';
import { reauthUrl, setupUrl } from './twoFactor';

const query = (url: string) => new URL(url, 'http://panel.test').searchParams;

describe('two-step verification links', () => {
  it('signs in again and comes back to the page', () => {
    const params = query(reauthUrl('/orders?status=paid'));

    expect(params.get('reauth')).toBe('1');
    expect(params.get('next')).toBe('/orders?status=paid');
  });

  it('sets up the factor, then signs in again with it', () => {
    const params = query(setupUrl('webauthn', '/organization'));

    expect(params.get('setup')).toBe('webauthn');
    const then = query(params.get('next') ?? '');
    expect(then.get('reauth')).toBe('1');
    expect(then.get('next')).toBe('/organization');
  });
});
