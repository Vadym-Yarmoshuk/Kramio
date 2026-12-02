import { describe, expect, it } from 'vitest';
import { presetRange } from './reportRange';

describe('presetRange', () => {
  const today = new Date(2026, 2, 15); // 15 March 2026

  it('counts the last 30 days with today', () => {
    expect(presetRange('last30', today)).toEqual({ from: '2026-02-14', to: '2026-03-15' });
  });

  it('covers this month, the whole last month and this year', () => {
    expect(presetRange('thisMonth', today)).toEqual({ from: '2026-03-01', to: '2026-03-15' });
    expect(presetRange('lastMonth', today)).toEqual({ from: '2026-02-01', to: '2026-02-28' });
    expect(presetRange('thisYear', today)).toEqual({ from: '2026-01-01', to: '2026-03-15' });
  });

  it('goes back to December in January', () => {
    expect(presetRange('lastMonth', new Date(2026, 0, 10))).toEqual({ from: '2025-12-01', to: '2025-12-31' });
  });
});
