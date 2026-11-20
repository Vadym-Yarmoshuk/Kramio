import * as React from 'react';
import CssBaseline from '@mui/material/CssBaseline';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import AppTheme from '../theme/shared/AppTheme';
import { dataGridCustomizations } from '../theme/dashboard/dataGrid';
import { sidebarCustomizations } from '../theme/dashboard/sidebar';
import { formInputCustomizations } from '../theme/dashboard/formInput';
import { chartsCustomizations } from '../theme/dashboard/charts';
import NotificationsProvider from '../hooks/useNotifications/NotificationsProvider';
import DialogsProvider from '../hooks/useDialogs/DialogsProvider';
import { MUI_LOCALES, currentLanguage } from '../i18n';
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

const themeComponents = {
  ...dataGridCustomizations,
  ...sidebarCustomizations,
  ...formInputCustomizations,
  ...chartsCustomizations,
};

export default function AppProviders({ children }: { children: React.ReactNode }) {
  // Subscribes to language changes, so the MUI locale and <html lang> update.
  useTranslation();
  const language = currentLanguage();
  const locales = React.useMemo(() => MUI_LOCALES[language], [language]);

  React.useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  return (
    <QueryClientProvider client={queryClient}>
      <AppTheme themeComponents={themeComponents} locales={locales}>
        <CssBaseline enableColorScheme />
        <NotificationsProvider>
          <DialogsProvider>{children}</DialogsProvider>
        </NotificationsProvider>
      </AppTheme>
    </QueryClientProvider>
  );
}
