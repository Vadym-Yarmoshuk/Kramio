import * as React from 'react';
import CssBaseline from '@mui/material/CssBaseline';
import type { ThemeOptions } from '@mui/material/styles';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import AppTheme from '../theme/AppTheme';
import NotificationsProvider from '../hooks/useNotifications/NotificationsProvider';
import DialogsProvider from '../hooks/useDialogs/DialogsProvider';
import { MUI_LOCALES, currentLanguage, type LanguageCode } from '../i18n';
import { ApiError } from '../api/client';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // Do not retry client errors such as 403/404; retry network and server errors once.
      retry: (failureCount, error) =>
        !(error instanceof ApiError && error.status < 500) && failureCount < 1,
    },
  },
});

export interface AppSetup {
  /** Theme overrides one app adds (the panel: Data Grid and charts). */
  extraComponents?: ThemeOptions['components'];
  /** MUI locale objects one app adds, per language. */
  locales?: Partial<Record<LanguageCode, object[]>>;
}

export default function AppProviders({ children, extraComponents, locales: extraLocales }: AppSetup & { children: React.ReactNode }) {
  // Subscribes to language changes, so the MUI locale and <html lang> update.
  useTranslation();
  const language = currentLanguage();
  const locales = React.useMemo(() => [...MUI_LOCALES[language], ...(extraLocales?.[language] ?? [])], [language, extraLocales]);

  React.useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  return (
    <QueryClientProvider client={queryClient}>
      <AppTheme locales={locales} extraComponents={extraComponents}>
        <CssBaseline enableColorScheme />
        <NotificationsProvider>
          <DialogsProvider>{children}</DialogsProvider>
        </NotificationsProvider>
      </AppTheme>
    </QueryClientProvider>
  );
}
