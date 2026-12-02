import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type * as Api from '../api/generated/model';

// Response types of the public storefront API, generated from the OpenAPI schema.
export type StorefrontStore = Api.StorefrontStore;
export type CatalogVariant = Api.StorefrontVariant;
export type CatalogImage = Api.StorefrontImage;
export type CatalogProduct = Api.StorefrontProduct;
export type CatalogPage = Api.StorefrontProductPage;
export type CatalogCategory = Api.StorefrontCategory;
export type CartLine = Api.CartLine;
export type Cart = Api.Cart;
export type ShippingOption = Api.ShippingOption;
export type CheckoutOptions = Api.CheckoutOptions;
export type PaymentInfo = Api.PaymentInstructions | null;
export type GuestOrder = Api.PublicOrder;
export type PickupPoint = Api.PickupPoint;
export type PublicDownload = Api.PublicDownload;
export type DownloadLink = Api.DownloadLink;
export type AccountState = Api.AccountState;
export type AccountOrder = Api.AccountOrder;
export type SavedAddress = Api.SavedAddress;
export type ProductReviews = Api.ProductReviews;

export const storefrontBase = (storeId: string) => `/api/v1/storefront/stores/${storeId}`;

/** The signed-in buyer (or null) and whether buyer accounts are switched on. */
export function useBuyerAccount(storeId: string) {
  return useQuery({
    queryKey: ['storefront', storeId, 'account'],
    queryFn: () => api<AccountState>(`${storefrontBase(storeId)}/account/`),
    staleTime: 60_000,
  });
}

/** The signed-in buyer's saved addresses for this store's organization (default first). */
export function useSavedAddresses(storeId: string, enabled: boolean) {
  return useQuery({
    queryKey: ['storefront', storeId, 'account', 'addresses'],
    queryFn: () => api<SavedAddress[]>(`${storefrontBase(storeId)}/account/addresses/`),
    enabled,
  });
}

/** One line for an address: "ul. Nowa 5, 00-001 Warszawa". */
export function addressLine(address: Pick<SavedAddress, 'company' | 'line1' | 'line2' | 'postal_code' | 'city'>): string {
  return [address.company, address.line1, address.line2, `${address.postal_code} ${address.city}`].filter(Boolean).join(', ');
}

/** Full-page URL that starts sign-in (or sign-up) at Keycloak and comes back to `next`. */
export function accountLoginUrl(storeId: string, next: string, register = false): string {
  const query = new URLSearchParams({ next, ...(register ? { mode: 'register' } : {}) });
  return `${storefrontBase(storeId)}/account/login/?${query.toString()}`;
}

export function useStorefrontStore(storeId: string) {
  return useQuery({
    queryKey: ['storefront', storeId, 'store'],
    queryFn: () => api<StorefrontStore>(`${storefrontBase(storeId)}/`),
    staleTime: 5 * 60_000,
  });
}

/** `sort` of the product list (plan U2.9); empty: relevance with a search, else the name. */
export const PRODUCT_SORTS = ['relevance', 'name', 'price_asc', 'price_desc', 'newest'] as const;
export type ProductSort = (typeof PRODUCT_SORTS)[number];

export interface CatalogFilters {
  q?: string;
  category?: string;
  sort?: ProductSort | '';
  /** Chosen attribute values by code (`attr.<code>` in the API). */
  attributes?: Record<string, string[]>;
}

function catalogUrl(storeId: string, page: number, pageSize: number, filters: CatalogFilters): string {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (filters.q) query.set('q', filters.q);
  if (filters.category) query.set('category', filters.category);
  if (filters.sort) query.set('sort', filters.sort);
  for (const [code, values] of Object.entries(filters.attributes ?? {})) {
    for (const value of values) query.append(`attr.${code}`, value);
  }
  return `${storefrontBase(storeId)}/products/?${query.toString()}`;
}

export function useCatalog(storeId: string, page: number, pageSize = 12, filters: CatalogFilters = {}) {
  return useQuery({
    queryKey: ['storefront', storeId, 'catalog', page, pageSize, filters.q ?? '', filters.category ?? '', filters.sort ?? '', filters.attributes ?? {}],
    queryFn: () => api<CatalogPage>(catalogUrl(storeId, page, pageSize, filters)),
  });
}

export function useCategories(storeId: string) {
  return useQuery({
    queryKey: ['storefront', storeId, 'categories'],
    queryFn: () => api<CatalogCategory[]>(`${storefrontBase(storeId)}/categories/`),
    staleTime: 5 * 60_000,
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
