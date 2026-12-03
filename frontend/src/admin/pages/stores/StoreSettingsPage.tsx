import * as React from 'react';
import Autocomplete from '@mui/material/Autocomplete';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import CircularProgress from '@mui/material/CircularProgress';
import FormControlLabel from '@mui/material/FormControlLabel';
import InputAdornment from '@mui/material/InputAdornment';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import Switch from '@mui/material/Switch';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import OpenInNewRoundedIcon from '@mui/icons-material/OpenInNewRounded';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useParams, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { CheckoutSettings, Store, StoreStatus } from '../../../api/types';
import PageContainer from '../../../layout/dashboard/PageContainer';
import QueryError from '../../../components/QueryError';
import StatusChip from '../../../components/StatusChip';
import { useSession } from '../../../session/SessionProvider';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { BRAND_COLOR_EXAMPLE, isHexColor } from '../../../theme/branding';
import { ColorSwatchInput, FramedArea } from '../../../theme/layout';
import { moduleStoreSettingsTabs } from '../../../modules/registry';
import DiscountCodesPanel from './DiscountCodesPanel';
import DomainPanel from './DomainPanel';
import EmailPreviewPanel from './EmailPreviewPanel';
import InvoiceSettingsPanel from './InvoiceSettingsPanel';
import ShippingMethodsPanel from './ShippingMethodsPanel';
import AttributesPanel from './AttributesPanel';

const CORE_TABS = ['general', 'branding', 'domain', 'attributes', 'checkout', 'shipping', 'discounts', 'invoices', 'emails'] as const;

type StoreChange = { kind: 'patch'; body: Partial<Store> } | { kind: 'logo'; file: File } | { kind: 'removeLogo' };

/** Saves store fields or the logo and puts the returned store into the session's store list. */
function useSaveStore(store: Store) {
  const { t } = useTranslation();
  const { organization } = useSession();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  return useMutation({
    mutationFn: (change: StoreChange) => {
      if (change.kind === 'patch') return api<Store>(`/api/v1/stores/${store.id}/`, { method: 'PATCH', body: change.body });
      if (change.kind === 'removeLogo') return api<Store>(`/api/v1/stores/${store.id}/logo/`, { method: 'DELETE' });
      const body = new FormData();
      body.append('image', change.file);
      return api<Store>(`/api/v1/stores/${store.id}/logo/`, { method: 'POST', body });
    },
    onSuccess: (saved) => {
      queryClient.setQueryData<Store[]>(['org', organization?.id, 'stores'], (stores) =>
        stores?.map((item) => (item.id === saved.id ? saved : item)),
      );
      notifications.show(t('common.saved'), { severity: 'success', autoHideDuration: 3000 });
    },
    onError: (error: Error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 6000 }),
  });
}

function GeneralPanel({ store, editable }: { store: Store; editable: boolean }) {
  const { t } = useTranslation();
  const save = useSaveStore(store);
  const [form, setForm] = React.useState({
    name: store.name,
    slug: store.slug,
    default_currency: store.default_currency,
    default_locale: store.default_locale,
    timezone: store.timezone,
    status: store.status,
  });
  return (
    <Card variant="outlined">
      <CardContent>
        <Stack component="form" spacing={2} sx={{ maxWidth: 640 }} onSubmit={(event) => { event.preventDefault(); save.mutate({ kind: 'patch', body: form }); }}>
          <TextField label={t('common.name')} required disabled={!editable} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
          <TextField label={t('common.slug')} disabled={!editable} value={form.slug} helperText={t('stores.slugHint')} onChange={(event) => setForm({ ...form, slug: event.target.value })} />
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField
              fullWidth
              label={t('stores.currency')}
              disabled={!editable}
              value={form.default_currency}
              helperText={t('stores.currencyHint')}
              slotProps={{ htmlInput: { maxLength: 3 } }}
              onChange={(event) => setForm({ ...form, default_currency: event.target.value.toUpperCase() })}
            />
            <TextField fullWidth label={t('stores.locale')} disabled={!editable} value={form.default_locale} onChange={(event) => setForm({ ...form, default_locale: event.target.value })} />
          </Stack>
          <TextField label={t('stores.timezone')} disabled={!editable} value={form.timezone} onChange={(event) => setForm({ ...form, timezone: event.target.value })} />
          <TextField select label={t('common.status')} disabled={!editable} value={form.status} helperText={t('stores.statusHint')} onChange={(event) => setForm({ ...form, status: event.target.value as StoreStatus })}>
            {(['draft', 'active', 'suspended'] as StoreStatus[]).map((status) => (
              <MenuItem key={status} value={status}>
                {t(`status.store.${status}`)}
              </MenuItem>
            ))}
          </TextField>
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

function BrandingPanel({ store, editable }: { store: Store; editable: boolean }) {
  const { t } = useTranslation();
  const save = useSaveStore(store);
  const [form, setForm] = React.useState({ tagline: store.tagline, primary_color: store.primary_color });
  const colorValid = form.primary_color === '' || isHexColor(form.primary_color);

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack spacing={3} sx={{ maxWidth: 640 }}>
          <Stack spacing={1.5}>
            <Typography variant="subtitle2">{t('branding.logo')}</Typography>
            <FramedArea sx={{ width: 220, height: 90 }}>
              {store.logo_url ? (
                <Box component="img" src={store.logo_url} alt={t('branding.logo')} sx={{ maxWidth: '90%', maxHeight: '80%', objectFit: 'contain' }} />
              ) : (
                <Typography variant="caption">
                  {t('branding.noLogo')}
                </Typography>
              )}
            </FramedArea>
            {editable && (
              <Stack direction="row" spacing={1}>
                <Button component="label" nativeButton={false} variant="outlined" disabled={save.isPending}>
                  {t('branding.uploadLogo')}
                  <input
                    hidden
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      if (file) save.mutate({ kind: 'logo', file });
                      event.target.value = '';
                    }}
                  />
                </Button>
                {store.logo_url && (
                  <Button color="error" disabled={save.isPending} onClick={() => save.mutate({ kind: 'removeLogo' })}>
                    {t('branding.removeLogo')}
                  </Button>
                )}
              </Stack>
            )}
            <Typography variant="caption">
              {t('branding.logoHint')}
            </Typography>
          </Stack>
          <Stack component="form" spacing={2} onSubmit={(event) => { event.preventDefault(); save.mutate({ kind: 'patch', body: form }); }}>
            <TextField
              label={t('branding.tagline')}
              disabled={!editable}
              value={form.tagline}
              helperText={t('branding.taglineHint')}
              slotProps={{ htmlInput: { maxLength: 255 } }}
              onChange={(event) => setForm({ ...form, tagline: event.target.value })}
            />
            <Stack direction="row" spacing={2} sx={{ alignItems: 'flex-start' }}>
              <TextField
                label={t('branding.primaryColor')}
                disabled={!editable}
                value={form.primary_color}
                placeholder={BRAND_COLOR_EXAMPLE}
                error={!colorValid}
                helperText={colorValid ? t('branding.primaryColorHint') : t('branding.colorInvalid')}
                onChange={(event) => setForm({ ...form, primary_color: event.target.value.trim() })}
                slotProps={{
                  input: {
                    startAdornment: (
                      <InputAdornment position="start">
                        <ColorSwatchInput
                          type="color"
                          aria-label={t('branding.pickColor')}
                          disabled={!editable}
                          value={(isHexColor(form.primary_color) ? form.primary_color : BRAND_COLOR_EXAMPLE).toLowerCase()}
                          onChange={(event) => setForm({ ...form, primary_color: event.target.value.toUpperCase() })}
                        />
                      </InputAdornment>
                    ),
                  },
                }}
                sx={{ flex: 1 }}
              />
              {form.primary_color && (
                <Button onClick={() => setForm({ ...form, primary_color: '' })} disabled={!editable} sx={{ mt: 1 }}>
                  {t('branding.useDefaultColor')}
                </Button>
              )}
            </Stack>
            {editable && (
              <Button type="submit" variant="contained" sx={{ alignSelf: 'start' }} disabled={save.isPending || !colorValid}>
                {t('common.save')}
              </Button>
            )}
          </Stack>
        </Stack>
      </CardContent>
    </Card>
  );
}

function CheckoutPanel({ store, editable }: { store: Store; editable: boolean }) {
  const { t } = useTranslation();
  const { organization } = useSession();
  const notifications = useNotifications();
  const queryClient = useQueryClient();
  const queryKey = ['org', organization?.id, 'checkout-settings', store.id];
  const settingsQuery = useQuery({ queryKey, queryFn: () => api<CheckoutSettings>(`/api/v1/stores/${store.id}/checkout-settings/`) });
  const [form, setForm] = React.useState<CheckoutSettings | null>(null);
  React.useEffect(() => {
    if (settingsQuery.data) setForm(settingsQuery.data);
  }, [settingsQuery.data]);
  const save = useMutation({
    mutationFn: (body: CheckoutSettings) => api<CheckoutSettings>(`/api/v1/stores/${store.id}/checkout-settings/`, { method: 'PATCH', body }),
    onSuccess: (saved) => {
      queryClient.setQueryData(queryKey, saved);
      notifications.show(t('common.saved'), { severity: 'success', autoHideDuration: 3000 });
    },
    onError: (error: Error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 6000 }),
  });

  if (!form) return settingsQuery.error ? <QueryError error={settingsQuery.error} /> : <CircularProgress />;
  const field = (key: keyof CheckoutSettings) => ({
    disabled: !editable,
    value: form[key] as string | number,
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: event.target.value }),
  });

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack component="form" spacing={2.5} sx={{ maxWidth: 640 }} onSubmit={(event) => { event.preventDefault(); save.mutate(form); }}>
          <Typography variant="subtitle2">{t('checkoutSettings.taxes')}</Typography>
          <TextField
            label={t('checkoutSettings.vatRate')}
            type="number"
            {...field('vat_rate_percent')}
            helperText={t('checkoutSettings.vatRateHint')}
            slotProps={{ htmlInput: { min: 0, max: 99.99, step: '0.01' }, input: { endAdornment: <InputAdornment position="end">%</InputAdornment> } }}
          />
          <Typography variant="subtitle2">{t('checkoutSettings.delivery')}</Typography>
          <Autocomplete
            multiple
            freeSolo
            disabled={!editable}
            options={['PL', 'DE', 'CZ', 'SK', 'LT', 'AT', 'FR', 'NL', 'GB', 'US']}
            value={form.shipping_countries}
            onChange={(_, value) => setForm({ ...form, shipping_countries: value.map((code) => code.trim().toUpperCase()).filter(Boolean) })}
            renderValue={(value, getItemProps) =>
              value.map((option, index) => <Chip size="small" label={option} {...getItemProps({ index })} key={option} />)
            }
            renderInput={(params) => <TextField {...params} label={t('checkoutSettings.countries')} helperText={t('checkoutSettings.countriesHint')} />}
          />
          <Typography variant="subtitle2">{t('checkoutSettings.bankTransfer')}</Typography>
          <FormControlLabel
            control={<Switch checked={form.bank_transfer_enabled} disabled={!editable} onChange={(event) => setForm({ ...form, bank_transfer_enabled: event.target.checked })} />}
            label={t('checkoutSettings.bankTransferEnabled')}
          />
          <TextField label={t('checkoutSettings.recipient')} {...field('bank_recipient')} />
          <TextField label={t('checkoutSettings.account')} {...field('bank_account')} required={form.bank_transfer_enabled} />
          <TextField label={t('checkoutSettings.dueDays')} type="number" {...field('bank_transfer_due_days')} slotProps={{ htmlInput: { min: 1, max: 60 } }} />
          <Typography variant="subtitle2">{t('checkoutSettings.legal')}</Typography>
          <TextField label={t('checkoutSettings.termsUrl')} type="url" {...field('terms_url')} placeholder="https://…" />
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField fullWidth label={t('checkoutSettings.termsVersion')} {...field('terms_version')} helperText={t('checkoutSettings.termsVersionHint')} />
            <TextField fullWidth label={t('checkoutSettings.withdrawalDays')} type="number" {...field('withdrawal_days')} slotProps={{ htmlInput: { min: 0, max: 365 } }} />
          </Stack>
          <Typography variant="caption">
            {t('checkoutSettings.legalHint')}
          </Typography>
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

export default function StoreSettingsPage() {
  const { t } = useTranslation();
  const { storeId } = useParams();
  const { stores, can } = useSession();
  const [params, setParams] = useSearchParams();
  const extraTabs = moduleStoreSettingsTabs();
  const tabKeys: string[] = [...CORE_TABS, ...extraTabs.map((extra) => extra.key)];
  const requested = params.get('tab') ?? '';
  const tab = tabKeys.includes(requested) ? requested : 'general';
  const extraTab = extraTabs.find((extra) => extra.key === tab);
  const store = stores.find((item) => item.id === storeId);
  const editable = can('manageStores');

  return (
    <PageContainer
      title={store?.name ?? t('stores.title')}
      breadcrumbs={[{ title: t('stores.title'), path: '/stores' }, { title: store?.name ?? '…' }]}
      actions={
        store && (
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
            <StatusChip kind="store" value={store.status} size="medium" />
            {store.status === 'active' && (
              <Button href={store.storefront_url} target="_blank" rel="noreferrer" endIcon={<OpenInNewRoundedIcon />}>
                {t('layout.openStorefront')}
              </Button>
            )}
          </Stack>
        )
      }
    >
      {!store ? (
        <CircularProgress />
      ) : (
        <Stack spacing={2}>
          <Tabs value={tab} onChange={(_, value: string) => setParams({ tab: value }, { replace: true })} variant="scrollable">
            {CORE_TABS.map((key) => (
              <Tab key={key} value={key} label={t(`storeSettings.tabs.${key}`)} />
            ))}
            {extraTabs.map((extra) => (
              <Tab key={extra.key} value={extra.key} label={t(extra.labelKey)} />
            ))}
          </Tabs>
          {tab === 'general' && <GeneralPanel key={store.updated_at} store={store} editable={editable} />}
          {tab === 'branding' && <BrandingPanel key={store.updated_at} store={store} editable={editable} />}
          {tab === 'domain' && <DomainPanel store={store} editable={editable} />}
          {tab === 'checkout' && <CheckoutPanel store={store} editable={editable} />}
          {tab === 'attributes' && <AttributesPanel store={store} editable={editable} />}
          {tab === 'shipping' && <ShippingMethodsPanel store={store} editable={editable} />}
          {tab === 'discounts' && <DiscountCodesPanel store={store} editable={editable} />}
          {tab === 'invoices' && <InvoiceSettingsPanel store={store} editable={editable} />}
          {tab === 'emails' && <EmailPreviewPanel store={store} />}
          {extraTab && <extraTab.component store={store} editable={editable} />}
        </Stack>
      )}
    </PageContainer>
  );
}
