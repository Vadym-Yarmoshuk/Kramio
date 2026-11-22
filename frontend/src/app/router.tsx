import type * as React from 'react';
import { createBrowserRouter } from 'react-router';
// Discovers src/modules/*/ before the routes below are built.
import '../modules';
import { moduleRoutes } from '../modules/registry';

/** Loads a page module on demand, so the storefront never downloads panel code. */
const page = (load: () => Promise<{ default: React.ComponentType }>) => async () => ({ Component: (await load()).default });

/**
 * One router for the three surfaces of the template:
 * - `/sign-in` public sign-in (redirects to Keycloak),
 * - `/store/:storeId/*` the public storefront,
 * - everything else: the merchant panel (requires a session).
 */
export const router = createBrowserRouter([
  { path: '/sign-in', lazy: page(() => import('../auth/SignInPage')) },
  {
    path: '/store/:storeId',
    lazy: page(() => import('../storefront/StorefrontLayout')),
    children: [
      { index: true, lazy: page(() => import('../storefront/StorefrontHome')) },
      { path: 'product/:slug', lazy: page(() => import('../storefront/ProductPage')) },
      { path: 'checkout', lazy: page(() => import('../storefront/CheckoutPage')) },
      { path: 'order/:orderId', lazy: page(() => import('../storefront/GuestOrderPage')) },
    ],
  },
  {
    path: '/',
    lazy: page(() => import('../admin/AdminLayout')),
    children: [
      { index: true, lazy: page(() => import('../admin/pages/OverviewPage')) },
      { path: 'orders', lazy: page(() => import('../admin/pages/orders/OrdersPage')) },
      { path: 'orders/:orderId', lazy: page(() => import('../admin/pages/orders/OrderDetailPage')) },
      { path: 'products', lazy: page(() => import('../admin/pages/products/ProductsPage')) },
      { path: 'products/:productId', lazy: page(() => import('../admin/pages/products/ProductDetailPage')) },
      { path: 'categories', lazy: page(() => import('../admin/pages/CategoriesPage')) },
      { path: 'inventory', lazy: page(() => import('../admin/pages/InventoryPage')) },
      { path: 'customers', lazy: page(() => import('../admin/pages/customers/CustomersPage')) },
      { path: 'customers/:customerId', lazy: page(() => import('../admin/pages/customers/CustomerDetailPage')) },
      { path: 'stores', lazy: page(() => import('../admin/pages/StoresPage')) },
      { path: 'stores/:storeId', lazy: page(() => import('../admin/pages/stores/StoreSettingsPage')) },
      { path: 'organization', lazy: page(() => import('../admin/pages/OrganizationPage')) },
      { path: 'invite', lazy: page(() => import('../admin/pages/AcceptInvitationPage')) },
      // Pages added by modules (src/modules/<name>/index.ts).
      ...moduleRoutes().map((route) => ({ path: route.path, lazy: page(route.load) })),
      { path: '*', lazy: page(() => import('./NotFoundPage')) },
    ],
  },
]);
