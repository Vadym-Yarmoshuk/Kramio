import { describe, expect, it } from 'vitest';
import i18n from '../i18n';
import { formatDate, formatMoney, formatNumber } from './format';

// Intl output contains non-breaking spaces; normalise them so assertions stay readable.
const plain = (value: string) => value.replace(/[  ]/g, ' ');

describe('formatMoney', () => {
  it('shows a dash for a missing amount', () => {
    expect(formatMoney(null, 'PLN')).toBe('—');
    expect(formatMoney('', 'PLN')).toBe('—');
  });

  it('formats decimal strings from the API in the current language', async () => {
    await i18n.changeLanguage('pl');
    expect(plain(formatMoney('1234.50', 'PLN'))).toBe('1234,50 zł');

    await i18n.changeLanguage('en');
    expect(plain(formatMoney('1234.50', 'EUR'))).toBe('€1,234.50');
  });
});

describe('formatDate', () => {
  it('shows a dash for a missing date', () => {
    expect(formatDate(undefined)).toBe('—');
  });

  it('formats an ISO date', () => {
    expect(formatDate('2026-11-20T12:00:00Z')).toBe('20 Nov 2026');
  });
});

describe('formatNumber', () => {
  it('groups thousands in Polish', async () => {
    await i18n.changeLanguage('pl');
    expect(plain(formatNumber(1234567))).toBe('1 234 567');
  });
});
