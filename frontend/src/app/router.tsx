import { createBrowserRouter } from 'react-router';
// Discovers src/modules/*/ before the routes below are built.
import '../modules';
import { moduleRoutes } from '../modules/registry';
import { page } from './lazyPage';

/**
 * The merchant panel app (index.html, the panel host):
 * - `/sign-in` public sign-in (redirects to Keycloak),
 * - everything else: the panel (requires a session).
 * The storefront is a separate app on its own host (src/storefront/router.tsx).
 */
export const router = createBrowserRouter([
  { path: '/sign-in', lazy: page(() => import('../auth/SignInPage')) },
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
      { path: 'reviews', lazy: page(() => import('../admin/pages/ReviewsPage')) },
      { path: 'customers', lazy: page(() => import('../admin/pages/customers/CustomersPage')) },
      { path: 'reports', lazy: page(() => import('../admin/pages/ReportsPage')) },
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
