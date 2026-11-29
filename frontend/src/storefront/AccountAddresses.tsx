import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import QueryError from '../components/QueryError';
import { type SavedAddress, addressLine, storefrontBase, useSavedAddresses } from './api';

const emptyForm = { first_name: '', last_name: '', company: '', line1: '', line2: '', postal_code: '', city: '', country_code: 'PL', phone: '' };

/** The buyer's saved addresses for this shop: default first, add, make default, delete. */
export default function AccountAddresses({ storeId }: { storeId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const addressesQuery = useSavedAddresses(storeId, true);
  const [form, setForm] = React.useState<typeof emptyForm | null>(null);
  const base = `${storefrontBase(storeId)}/account/addresses/`;
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['storefront', storeId, 'account', 'addresses'] });
  const change = useMutation({
    mutationFn: ({ address, remove }: { address: SavedAddress; remove?: boolean }) =>
      remove
        ? api(`${base}${address.id}/`, { method: 'DELETE' })
        : api(`${base}${address.id}/`, { method: 'PATCH', body: { is_default: true } }),
    onSuccess: refresh,
  });
  const add = useMutation({
    mutationFn: (body: typeof emptyForm) => api<SavedAddress>(base, { method: 'POST', body }),
    onSuccess: async () => {
      setForm(null);
      await refresh();
    },
  });
  const field = (key: keyof typeof emptyForm, label: string, required = false) =>
    form && (
      <TextField
        size="small"
        fullWidth
        required={required}
        label={label}
        value={form[key]}
        onChange={(event) => setForm({ ...form, [key]: event.target.value })}
      />
    );

  return (
    <Stack spacing={1.5}>
      <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
        {t('account.addresses')}
      </Typography>
      <QueryError error={addressesQuery.error ?? change.error} />
      {addressesQuery.data?.length === 0 && !form && <Typography variant="hint">{t('account.noAddresses')}</Typography>}
      {addressesQuery.data?.map((address) => (
        <Stack key={address.id} spacing={0.5}>
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
            <Typography variant="body2">{addressLine(address)}</Typography>
            {address.is_default && <Chip size="small" variant="outlined" label={t('account.default')} />}
          </Stack>
          <Stack direction="row" spacing={1}>
            {!address.is_default && (
              <Button size="small" disabled={change.isPending} onClick={() => change.mutate({ address })}>
                {t('account.makeDefault')}
              </Button>
            )}
            <Button size="small" color="error" disabled={change.isPending} onClick={() => change.mutate({ address, remove: true })}>
              {t('common.delete')}
            </Button>
          </Stack>
        </Stack>
      ))}
      {form ? (
        <Stack
          component="form"
          spacing={1.5}
          onSubmit={(event: React.FormEvent) => {
            event.preventDefault();
            add.mutate(form);
          }}
        >
          {add.error && <Alert severity="error">{add.error.message}</Alert>}
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
            {field('first_name', t('common.firstName'), true)}
            {field('last_name', t('common.lastName'), true)}
          </Stack>
          {field('company', t('address.company'))}
          {field('line1', t('address.line1'), true)}
          {field('line2', t('address.line2'))}
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
            {field('postal_code', t('address.postalCode'), true)}
            {field('city', t('address.city'), true)}
          </Stack>
          {field('phone', t('common.phone'))}
          <Stack direction="row" spacing={1}>
            <Button type="submit" variant="contained" size="small" disabled={add.isPending}>
              {t('common.save')}
            </Button>
            <Button size="small" onClick={() => setForm(null)}>
              {t('common.cancel')}
            </Button>
          </Stack>
        </Stack>
      ) : (
        <Button variant="outlined" size="small" sx={{ alignSelf: 'start' }} onClick={() => setForm(emptyForm)}>
          {t('account.addAddress')}
        </Button>
      )}
    </Stack>
  );
}
