import { formatMoney } from './format';

interface TaxRow {
  rate: string;
  vat: string;
}

/** "23%: PLN 20.01 · 5%: PLN 1.29" for an order with several VAT rates, otherwise ''. */
export function vatByRate(rows: readonly TaxRow[] | undefined, currency: string): string {
  if (!rows || rows.length < 2) return '';
  return rows.map((row) => `${Number(row.rate)}%: ${formatMoney(row.vat, currency)}`).join(' · ');
}

/** "23%, 5%" from rates as decimal strings. */
export function ratesList(rates: readonly string[]): string {
  return rates.map((rate) => `${Number(rate)}%`).join(', ');
}
