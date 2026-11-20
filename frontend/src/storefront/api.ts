import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, withQuery } from '../api/client';
import type { Money } from '../api/types';

export interface StorefrontStore {
  id: string;
  name: string;
  currency: string;
  locale: string;
  tagline: string;
  primary_color: string | null;
  logo_url: string | null;
}

export interface CatalogVariant {
  id: string;
  sku: string;
  attributes: Record<string, string>;
  price: Money;
  currency: string;
  available: boolean;
}

export interface CatalogImage {
  id: string;
  url: string;
  alt_text: string;
  width: number;
  height: number;
}

export interface CatalogProduct {
  id: string;
  slug: string;
  name: string;
  description: string;
  product_type: 'physical' | 'digital';
  currency: string;
  available: boolean;
  images: CatalogImage[];
  variants: CatalogVariant[];
}

export interface CatalogPage {
  count: number;
  page: number;
  page_size: number;
  results: CatalogProduct[];
}

export interface CartLine {
  id: string;
  variant_id: string;
  product_name: string;
  sku: string;
  quantity: number;
  unit_price: Money | null;
  line_total: Money | null;
  currency: string;
  available: boolean;
  image_url: string | null;
}

export interface Cart {
  id: string;
  store_id: string;
  currency: string;
  items: CartLine[];
  subtotal: Money | null;
  expires_at: string;
}

export interface ShippingOption {
  code: string;
  name: string;
  price: Money;
  free_from: Money | null;
  cost: Money;
}

export interface CheckoutOptions {
  currency: string;
  checkout_available: boolean;
  items_total: Money;
  requires_shipping: boolean;
  shipping_countries: string[];
  shipping_methods: ShippingOption[];
  payment_methods: { code: string; name: string }[];
  vat_rate_percent: string;
  prices_include_vat: boolean;
  terms_version: string;
  terms_url: string;
  withdrawal_days: number;
}

export type PaymentInfo =
  | { type: 'bank_transfer'; recipient: string; account: string; title: string; amount: Money; currency: string; due_date: string }
  | { type: 'online'; provider: string; amount: Money }
  | null;

export interface GuestOrder {
  id: string;
  number: string;
  status: string;
  payment_status: string;
  currency: string;
  email: string;
  items: { product_name: string; sku: string; quantity: number; unit_price: Money; line_total: Money }[];
  items_total: Money;
  shipping_method: { code: string; name: string } | null;
  shipping_total: Money;
  tax_total: Money;
  vat_rate_percent: string;
  total: Money;
  shipping_address: Record<string, string>;
  invoice_requested: boolean;
  created_at: string;
  payment: PaymentInfo;
  can_simulate_payment: boolean;
}

export const storefrontBase = (storeId: string) => `/api/v1/storefront/stores/${storeId}`;

export function useStorefrontStore(storeId: string) {
  return useQuery({
    queryKey: ['storefront', storeId, 'store'],
    queryFn: () => api<StorefrontStore>(`${storefrontBase(storeId)}/`),
    staleTime: 5 * 60_000,
  });
}

export function useCatalog(storeId: string, page: number, pageSize = 12) {
  return useQuery({
    queryKey: ['storefront', storeId, 'catalog', page, pageSize],
    queryFn: () => api<CatalogPage>(withQuery(`${storefrontBase(storeId)}/products/`, { page, page_size: pageSize })),
  });
}

export function useCatalogProduct(storeId: string, slug: string) {
  return useQuery({
    queryKey: ['storefront', storeId, 'product', slug],
    queryFn: () => api<CatalogProduct>(`${storefrontBase(storeId)}/products/${slug}/`),
  });
}

const cartKey = (storeId: string) => ['storefront', storeId, 'cart'];

/** The guest cart lives in an HttpOnly cookie; the API returns the full cart after every change. */
export function useCart(storeId: string, enabled = true) {
  return useQuery({
    queryKey: cartKey(storeId),
    queryFn: () => api<Cart>(`${storefrontBase(storeId)}/cart/`),
    enabled,
  });
}

export function useCartMutations(storeId: string) {
  const queryClient = useQueryClient();
  const onSuccess = (cart: Cart) => {
    queryClient.setQueryData(cartKey(storeId), cart);
    void queryClient.invalidateQueries({ queryKey: ['storefront', storeId, 'checkout'] });
  };
  const add = useMutation({
    mutationFn: ({ variantId, quantity = 1 }: { variantId: string; quantity?: number }) =>
      api<Cart>(`${storefrontBase(storeId)}/cart/items/`, { method: 'POST', body: { variant_id: variantId, quantity } }),
    onSuccess,
  });
  const update = useMutation({
    mutationFn: ({ itemId, quantity }: { itemId: string; quantity: number }) =>
      quantity > 0
        ? api<Cart>(`${storefrontBase(storeId)}/cart/items/${itemId}/`, { method: 'PATCH', body: { quantity } })
        : api<Cart>(`${storefrontBase(storeId)}/cart/items/${itemId}/`, { method: 'DELETE' }),
    onSuccess,
  });
  return { add, update };
}

export function resetCart(queryClient: ReturnType<typeof useQueryClient>, storeId: string) {
  queryClient.removeQueries({ queryKey: cartKey(storeId) });
}
