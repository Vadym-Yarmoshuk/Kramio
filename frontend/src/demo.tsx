import * as React from 'react';
import Alert from '@mui/material/Alert';
import { useTranslation } from 'react-i18next';

/**
 * Online demo settings, fixed at build time (VITE_DEMO_MODE=1). The backend's DEMO_MODE
 * resets the data every night and keeps mail and invitations to example addresses.
 */
export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === '1';
export const DEMO_EMAIL = import.meta.env.VITE_DEMO_EMAIL || 'demo@example.com';
export const DEMO_PASSWORD = import.meta.env.VITE_DEMO_PASSWORD || 'kramio-demo';

const DISMISSED_KEY = 'kramio.demoNoticeDismissed';

function dismissed(): boolean {
  try {
    return sessionStorage.getItem(DISMISSED_KEY) === '1';
  } catch {
    return false;
  }
}

/** A small notice in the corner of every page of the demo. */
export function DemoNotice() {
  const { t } = useTranslation();
  const [open, setOpen] = React.useState(() => DEMO_MODE && !dismissed());
  if (!open) return null;
  return (
    <Alert
      severity="info"
      variant="filled"
      onClose={() => {
        try {
          sessionStorage.setItem(DISMISSED_KEY, '1');
        } catch {
          // Private mode: the notice comes back on the next page load.
        }
        setOpen(false);
      }}
      sx={{ position: 'fixed', left: 16, bottom: 16, zIndex: (theme) => theme.zIndex.snackbar, maxWidth: 'calc(100vw - 32px)', width: 420 }}
    >
      {t('demo.notice')}
    </Alert>
  );
}
