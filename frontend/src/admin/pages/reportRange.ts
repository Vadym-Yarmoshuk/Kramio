export type Preset = 'last30' | 'thisMonth' | 'lastMonth' | 'thisYear' | 'custom';

/** YYYY-MM-DD of a local date. */
function isoDay(day: Date): string {
  return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`;
}

/** The first and last day (inclusive) of a report preset, in the browser's calendar. */
export function presetRange(preset: Exclude<Preset, 'custom'>, today = new Date()): { from: string; to: string } {
  const year = today.getFullYear();
  const month = today.getMonth();
  const ranges: Record<Exclude<Preset, 'custom'>, [Date, Date]> = {
    last30: [new Date(year, month, today.getDate() - 29), today],
    thisMonth: [new Date(year, month, 1), today],
    lastMonth: [new Date(year, month - 1, 1), new Date(year, month, 0)],
    thisYear: [new Date(year, 0, 1), today],
  };
  const [from, to] = ranges[preset];
  return { from: isoDay(from), to: isoDay(to) };
}
