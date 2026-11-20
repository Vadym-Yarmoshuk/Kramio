import { describe, expect, it } from 'vitest';
import { brandColorVars, isHexColor } from './branding';

describe('isHexColor', () => {
  it.each(['#1a2B3c', '#000000', '#FFFFFF'])('accepts %s', (value) => {
    expect(isHexColor(value)).toBe(true);
  });

  it.each([null, undefined, '', '#fff', '1a2b3c', '#1a2b3g', 'red', '#000000; background:url(x)'])(
    'rejects %s',
    (value) => {
      expect(isHexColor(value)).toBe(false);
    },
  );
});

describe('brandColorVars', () => {
  it('returns no variables for an invalid colour, so merchant input never reaches the stylesheet', () => {
    expect(brandColorVars('red; } body { display:none')).toEqual({});
    expect(brandColorVars(null)).toEqual({});
  });

  it('builds the primary palette variables from a valid colour', () => {
    const vars = brandColorVars('#336699');

    expect(vars['--template-palette-primary-main']).toBe('#336699');
    expect(vars['--template-palette-primary-mainChannel']).toBe('51 102 153');
    expect(vars['--template-palette-primary-light']).toMatch(/^#[0-9a-f]{6}$/);
    expect(vars['--template-palette-primary-dark']).toMatch(/^#[0-9a-f]{6}$/);
  });

  it('picks readable contrast text', () => {
    expect(brandColorVars('#1a237e')['--template-palette-primary-contrastText']).toBe('#fff');
    expect(brandColorVars('#ffeb3b')['--template-palette-primary-contrastText']).toBe('#000');
  });
});
