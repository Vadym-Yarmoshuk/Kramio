import * as React from 'react';
import { useStorefrontStore } from './api';

/**
 * Browser tab title for storefront pages, the same as the server-side title
 * (backend/apps/seo): "Page – Store" or the store name alone.
 */
export function useStoreTitle(storeId: string, page?: string) {
  const store = useStorefrontStore(storeId).data?.name;
  React.useEffect(() => {
    if (store) document.title = page ? `${page} – ${store}` : store;
  }, [store, page]);
}
