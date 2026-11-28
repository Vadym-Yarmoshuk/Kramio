import React from 'react';
import ReactDOM from 'react-dom/client';
import { RouterProvider, type createBrowserRouter } from 'react-router';
// Self-hosted font: no request to a third party (privacy, Content-Security-Policy).
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/700.css';
import '@fontsource/inter/800.css';
import '../i18n';
import AppProviders, { type AppSetup } from './AppProviders';

/**
 * Starts one of the two apps (panel or storefront) with the shared providers: theme,
 * translations, TanStack Query, notifications and dialogs.
 */
export function mountApp(router: ReturnType<typeof createBrowserRouter>, setup: AppSetup = {}) {
  ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      <AppProviders {...setup}>
        <RouterProvider router={router} />
      </AppProviders>
    </React.StrictMode>,
  );
}
