import { createBrowserRouter } from 'react-router';
import { page } from '../app/lazyPage';
import { domainStoreId } from './storeAddress';

/**
 * The public storefront app (storefront.html, the storefront host). It has no sign-in and
 * never loads panel code. Stores are addressed by UUID: `/store/<store-id>/…`; on a
 * store's own domain (plan U3.12) the same pages have short paths: `/`, `/product/…`.
 */
export const storefrontRouter = createBrowserRouter([
  {
    path: domainStoreId ? '/' : '/store/:storeId',
    lazy: page(() => import('./StorefrontLayout')),
    children: [
      { index: true, lazy: page(() => import('./StorefrontHome')) },
      { path: 'product/:slug', lazy: page(() => import('./ProductPage')) },
      { path: 'checkout', lazy: page(() => import('./CheckoutPage')) },
      { path: 'order/:orderId', lazy: page(() => import('./GuestOrderPage')) },
      { path: 'account', lazy: page(() => import('./AccountPage')) },
    ],
  },
  { path: '*', lazy: page(() => import('../app/NotFoundPage')) },
]);
