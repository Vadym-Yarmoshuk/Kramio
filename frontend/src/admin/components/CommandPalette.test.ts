import { describe, expect, it } from 'vitest';
import { plain } from './CommandPalette';

describe('plain', () => {
  it('drops case and Polish accents, ł included', () => {
    expect(plain('Łódź Żółć')).toBe('lodz zolc');
    expect(plain('Magazyn')).toBe('magazyn');
  });
});
