import List from '@mui/material/List';
import ListItem from '@mui/material/ListItem';
import ListItemText from '@mui/material/ListItemText';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { PrivacySettings } from '../../api/types';
import QueryError from '../../components/QueryError';
import useNotifications from '../../hooks/useNotifications/useNotifications';
import { useSession } from '../../session/SessionProvider';

const MONTHS = [12, 24, 36, 60, 120];

/** Data retention: the organization's choice for inactive customers and the fixed periods. */
export default function PrivacyPanel() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const { organization } = useSession();
  const queryKey = ['org', organization?.id, 'privacy-settings'];
  const query = useQuery({ queryKey, queryFn: () => api<PrivacySettings>('/api/v1/privacy/settings/') });
  const data = query.data;

  const change = async (value: string) => {
    try {
      const months = value === '' ? null : Number(value);
      const saved = await api<PrivacySettings>('/api/v1/privacy/settings/', { method: 'PATCH', body: { anonymize_customers_after_months: months } });
      queryClient.setQueryData(queryKey, saved);
      notifications.show(t('privacy.saved'), { severity: 'success', autoHideDuration: 3000 });
    } catch (error) {
      notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
    }
  };

  return (
    <Stack spacing={2} sx={{ maxWidth: 720 }}>
      <Typography variant="body2" color="textSecondary">
        {t('privacy.intro')}
      </Typography>
      <QueryError error={query.error} onRetry={() => void query.refetch()} />
      {data && (
        <>
          <TextField
            select
            label={t('privacy.inactiveCustomers')}
            value={data.anonymize_customers_after_months === null ? '' : String(data.anonymize_customers_after_months)}
            helperText={t('privacy.inactiveHint')}
            onChange={(event) => void change(event.target.value)}
          >
            <MenuItem value="">{t('privacy.never')}</MenuItem>
            {MONTHS.map((months) => (
              <MenuItem key={months} value={String(months)}>
                {t('privacy.afterMonths', { count: months })}
              </MenuItem>
            ))}
          </TextField>
          <Typography variant="subtitle2">{t('privacy.fixed')}</Typography>
          <List dense disablePadding>
            <ListItem disableGutters>
              <ListItemText primary={t('privacy.activity', { count: data.activity_retention_days })} />
            </ListItem>
            <ListItem disableGutters>
              <ListItemText primary={t('privacy.webhooks', { count: data.webhook_delivery_retention_days })} />
            </ListItem>
            <ListItem disableGutters>
              <ListItemText primary={t('privacy.downloads', { count: data.download_details_retention_days })} />
            </ListItem>
            <ListItem disableGutters>
              <ListItemText primary={t('privacy.invoices')} />
            </ListItem>
          </List>
        </>
      )}
    </Stack>
  );
}
