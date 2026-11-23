import React from 'react';
import ReactDOM from 'react-dom/client';
import { RouterProvider } from 'react-router';
// Self-hosted font: no request to a third party (privacy, Content-Security-Policy).
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/700.css';
import '@fontsource/inter/800.css';
import './i18n';
import AppProviders from './app/AppProviders';
import { router } from './app/router';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AppProviders>
      <RouterProvider router={router} />
    </AppProviders>
  </React.StrictMode>,
);
