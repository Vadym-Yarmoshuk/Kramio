import { describe, expect, it } from 'vitest';
import { ratesList, vatByRate } from './vat';

describe('vat', () => {
  it('lists VAT per rate only when an order has several rates', () => {
    expect(vatByRate([{ rate: '23.00', vat: '20.01' }], 'PLN')).toBe('');
    expect(vatByRate(undefined, 'PLN')).toBe('');
    const text = vatByRate(
      [
        { rate: '23.00', vat: '20.01' },
        { rate: '5.00', vat: '1.29' },
      ],
      'PLN',
    );
    expect(text).toMatch(/^23%: .*20\.01 · 5%: .*1\.29$/);
  });

  it('writes rates without trailing zeros', () => {
    expect(ratesList(['23.00', '5.00', '0.00'])).toBe('23%, 5%, 0%');
    expect(ratesList(['7.70'])).toBe('7.7%');
  });
});
