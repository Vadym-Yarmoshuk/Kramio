import { describe, expect, it } from 'vitest';
import { imageSrcSet, imageUrl } from './images';

describe('image URLs', () => {
  it('adds the width to URLs with and without a query', () => {
    expect(imageUrl('/api/v1/storefront/stores/s/images/i/', 640)).toBe('/api/v1/storefront/stores/s/images/i/?w=640');
    expect(imageUrl('/logo/?v=3', 320)).toBe('/logo/?v=3&w=320');
  });

  it('lists every rendition width in srcset', () => {
    expect(imageSrcSet('/img/')).toBe('/img/?w=320 320w, /img/?w=640 640w, /img/?w=1280 1280w');
  });
});
