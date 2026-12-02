import * as React from 'react';
import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { OrderSettings } from '../../api/types';
import QueryError from '../../components/QueryError';
import useNotifications from '../../hooks/useNotifications/useNotifications';
import { useSession } from '../../session/SessionProvider';

const SETTINGS_URL = '/api/v1/orders/settings/';

/** Organization -> Orders: how long a panel order holds stock (plan U3.6). */
export default function OrderSettingsPanel() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const { organization } = useSession();
  const queryKey = ['org', organization?.id, 'order-settings'];
  const query = useQuery({ queryKey, queryFn: () => api<OrderSettings>(SETTINGS_URL) });
  const [value, setValue] = React.useState<string | null>(null);
  const shown = value ?? String(query.data?.panel_order_expiry_days ?? '');

  const save = async () => {
    try {
      const saved = await api<OrderSettings>(SETTINGS_URL, { method: 'PATCH', body: { panel_order_expiry_days: Number(shown) } });
      queryClient.setQueryData(queryKey, saved);
      setValue(null);
      notifications.show(t('orderSettings.saved'), { severity: 'success', autoHideDuration: 3000 });
    } catch (error) {
      notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
    }
  };

  return (
    <Stack spacing={2} sx={{ maxWidth: 720 }}>
      <Typography variant="body2" color="textSecondary">
        {t('orderSettings.intro')}
      </Typography>
      <QueryError error={query.error} onRetry={() => void query.refetch()} />
      {query.data && (
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ alignItems: { sm: 'flex-start' } }}>
          <TextField
            label={t('orderSettings.expiryDays')}
            value={shown}
            onChange={(event) => setValue(event.target.value.replace(/[^0-9]/g, ''))}
            helperText={t('orderSettings.expiryHint')}
            slotProps={{ htmlInput: { inputMode: 'numeric', maxLength: 3 } }}
          />
          <Button variant="contained" disabled={value === null || shown === ''} onClick={() => void save()} sx={{ mt: { sm: 1 } }}>
            {t('common.save')}
          </Button>
        </Stack>
      )}
    </Stack>
  );
}
