import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import CircularProgress from '@mui/material/CircularProgress';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { InvoiceSettings, Store } from '../../../api/types';
import QueryError from '../../../components/QueryError';
import { useSession } from '../../../session/SessionProvider';
import useNotifications from '../../../hooks/useNotifications/useNotifications';

// The year for the example number; read once, not on every render.
const CURRENT_YEAR = new Date().getFullYear();

type Form = Pick<
  InvoiceSettings,
  'seller_name' | 'seller_address' | 'seller_tax_id' | 'place_of_issue' | 'number_prefix' | 'correction_prefix' | 'footer'
>;

/** The seller printed on the store's invoices. Issued invoices keep the values they had. */
export default function InvoiceSettingsPanel({ store, editable }: { store: Store; editable: boolean }) {
  const { organization } = useSession();
  const queryKey = React.useMemo(() => ['org', organization?.id, 'invoice-settings', store.id], [organization?.id, store.id]);
  const settingsQuery = useQuery({ queryKey, queryFn: () => api<InvoiceSettings>(`/api/v1/stores/${store.id}/invoice-settings/`) });
  if (!settingsQuery.data) return settingsQuery.error ? <QueryError error={settingsQuery.error} /> : <CircularProgress />;
  return <SettingsForm key={settingsQuery.data.updated_at} store={store} editable={editable} settings={settingsQuery.data} queryKey={queryKey} />;
}

function SettingsForm({ store, editable, settings, queryKey }: { store: Store; editable: boolean; settings: InvoiceSettings; queryKey: unknown[] }) {
  const { t } = useTranslation();
  const notifications = useNotifications();
  const queryClient = useQueryClient();
  const [form, setForm] = React.useState<Form>({
    seller_name: settings.seller_name ?? '',
    seller_address: settings.seller_address ?? '',
    seller_tax_id: settings.seller_tax_id ?? '',
    place_of_issue: settings.place_of_issue ?? '',
    number_prefix: settings.number_prefix ?? 'FV',
    correction_prefix: settings.correction_prefix ?? 'KOR',
    footer: settings.footer ?? '',
  });
  const save = useMutation({
    mutationFn: () => api<InvoiceSettings>(`/api/v1/stores/${store.id}/invoice-settings/`, { method: 'PATCH', body: form }),
    onSuccess: (saved) => {
      queryClient.setQueryData(queryKey, saved);
      notifications.show(t('common.saved'), { severity: 'success', autoHideDuration: 3000 });
    },
    onError: (error: Error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 6000 }),
  });
  const field = (key: keyof Form) => ({
    disabled: !editable,
    value: form[key],
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: event.target.value }),
  });
  const example = `${form.number_prefix || 'FV'}/1/${CURRENT_YEAR}`;
  const correctionExample = `${form.correction_prefix || 'KOR'}/1/${CURRENT_YEAR}`;

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack
          component="form"
          spacing={2}
          sx={{ maxWidth: 720 }}
          onSubmit={(event: React.FormEvent) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          {!settings.complete && <Alert severity="info">{t('invoices.settings.incomplete')}</Alert>}
          <Typography variant="hint">{t('invoices.settings.hint')}</Typography>
          <TextField label={t('invoices.settings.sellerName')} required {...field('seller_name')} />
          <TextField
            label={t('invoices.settings.sellerAddress')}
            required
            multiline
            minRows={2}
            helperText={t('invoices.settings.sellerAddressHint')}
            {...field('seller_address')}
          />
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField fullWidth label={t('invoices.settings.sellerTaxId')} required {...field('seller_tax_id')} />
            <TextField fullWidth label={t('invoices.settings.placeOfIssue')} {...field('place_of_issue')} />
          </Stack>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField
              fullWidth
              label={t('invoices.settings.prefix')}
              helperText={t('invoices.settings.prefixHint', { example })}
              slotProps={{ htmlInput: { maxLength: 20 } }}
              {...field('number_prefix')}
            />
            <TextField
              fullWidth
              label={t('invoices.settings.correctionPrefix')}
              helperText={t('invoices.settings.correctionPrefixHint', { example: correctionExample })}
              slotProps={{ htmlInput: { maxLength: 20 } }}
              {...field('correction_prefix')}
            />
          </Stack>
          <TextField label={t('invoices.settings.footer')} multiline minRows={2} helperText={t('invoices.settings.footerHint')} {...field('footer')} />
          <Typography variant="caption">{t('invoices.settings.disclaimer')}</Typography>
          {editable && (
            <Button type="submit" variant="contained" sx={{ alignSelf: 'start' }} disabled={save.isPending}>
              {t('common.save')}
            </Button>
          )}
        </Stack>
      </CardContent>
    </Card>
  );
}
