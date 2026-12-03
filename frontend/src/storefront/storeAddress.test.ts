import { describe, expect, it } from 'vitest';
import { buildStorePath } from './storeAddress';

describe('buildStorePath', () => {
  it('prefixes pages with the store on the platform host', () => {
    expect(buildStorePath('s1', '', false)).toBe('/store/s1');
    expect(buildStorePath('s1', 'checkout', false)).toBe('/store/s1/checkout');
    expect(buildStorePath('s1', 'product/beans', false)).toBe('/store/s1/product/beans');
  });

  it('uses short paths on the store domain', () => {
    expect(buildStorePath('s1', '', true)).toBe('/');
    expect(buildStorePath('s1', 'order/o1', true)).toBe('/order/o1');
  });
});
