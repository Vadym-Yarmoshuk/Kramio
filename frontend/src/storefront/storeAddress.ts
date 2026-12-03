import { useParams } from 'react-router';

/**
 * Plan U3.12: a store can have its own domain. There Django puts the store ID in
 * `<meta name="kramio-store">` and the paths are short (`/product/…`); on the platform's
 * storefront host they start with `/store/<store-id>`.
 */
function readDomainStoreId(): string | null {
  if (typeof document === 'undefined') return null;
  return document.querySelector<HTMLMetaElement>('meta[name="kramio-store"]')?.content || null;
}

export const domainStoreId: string | null = readDomainStoreId();

/** The path of a storefront page: `page` is '' for the home, else e.g. `checkout`. */
export function buildStorePath(storeId: string, page: string, onDomain: boolean): string {
  if (onDomain) return `/${page}`;
  return page ? `/store/${storeId}/${page}` : `/store/${storeId}`;
}

export function storePath(storeId: string, page = ''): string {
  return buildStorePath(storeId, page, domainStoreId !== null);
}

/** The current store: from the domain, else from the `/store/:storeId` path. */
export function useStoreId(): string {
  const { storeId = '' } = useParams();
  return domainStoreId ?? storeId;
}
