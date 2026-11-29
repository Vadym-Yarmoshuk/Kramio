import * as React from 'react';
import Button from '@mui/material/Button';
import FormControlLabel from '@mui/material/FormControlLabel';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import Switch from '@mui/material/Switch';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import DeleteOutlineOutlinedIcon from '@mui/icons-material/DeleteOutlineOutlined';
import EditIcon from '@mui/icons-material/Edit';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { Carrier, ShippingMethod, Store } from '../../../api/types';
import FormDialog from '../../../components/FormDialog';
import QueryError from '../../../components/QueryError';
import { useSession } from '../../../session/SessionProvider';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { formatMoney } from '../../../utils/format';

const empty = { code: '', name: '', price: '', free_from: '', is_active: true, position: 0, carrier: '', service: '' };

export default function ShippingMethodsPanel({ store, editable }: { store: Store; editable: boolean }) {
  const { t } = useTranslation();
  const { organization } = useSession();
  const queryClient = useQueryClient();
  const dialogs = useDialogs();
  const notifications = useNotifications();
  const base = `/api/v1/stores/${store.id}/shipping-methods/`;
  const queryKey = React.useMemo(() => ['org', organization?.id, 'shipping-methods', store.id], [organization?.id, store.id]);
  const methodsQuery = useQuery({ queryKey, queryFn: () => api<ShippingMethod[]>(base) });
  const carriersQuery = useQuery({
    queryKey: ['org', organization?.id, 'carriers'],
    queryFn: () => api<Carrier[]>('/api/v1/shipping/carriers/'),
  });
  const carriers = React.useMemo(() => carriersQuery.data ?? [], [carriersQuery.data]);
  const [editing, setEditing] = React.useState<ShippingMethod | null | undefined>(undefined);
  const [form, setForm] = React.useState(empty);
  const services = carriers.find((carrier) => carrier.code === form.carrier)?.services ?? [];
  const currency = store.default_currency;
  const methodCount = methodsQuery.data?.length ?? 0;

  const open = React.useCallback(
    (method: ShippingMethod | null) => {
      setForm(
        method
          ? {
              code: method.code,
              name: method.name,
              price: method.price,
              free_from: method.free_from ?? '',
              is_active: method.is_active,
              position: method.position,
              carrier: method.carrier ?? '',
              service: method.service ?? '',
            }
          : { ...empty, position: methodCount },
      );
      setEditing(method);
    },
    [methodCount],
  );

  const remove = React.useCallback(
    async (method: ShippingMethod) => {
      if (!(await dialogs.confirm(t('shippingMethods.deleteConfirm', { name: method.name }), { severity: 'error', okText: t('common.delete') }))) return;
      try {
        await api(`${base}${method.id}/`, { method: 'DELETE' });
        await queryClient.invalidateQueries({ queryKey });
      } catch (error) {
        notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
      }
    },
    [base, dialogs, notifications, queryClient, t, queryKey],
  );

  const columns = React.useMemo<GridColDef<ShippingMethod>[]>(
    () => [
      { field: 'name', headerName: t('common.name'), flex: 1, minWidth: 160 },
      { field: 'code', headerName: t('shippingMethods.code'), width: 150 },
      { field: 'price', headerName: t('shippingMethods.price'), width: 130, valueFormatter: (value: string) => formatMoney(value, currency) },
      {
        field: 'free_from',
        headerName: t('shippingMethods.freeFrom'),
        width: 150,
        valueFormatter: (value: string | null) => (value === null ? '—' : formatMoney(value, currency)),
      },
      {
        field: 'carrier',
        headerName: t('shippingMethods.carrier'),
        flex: 1,
        minWidth: 220,
        valueGetter: (_value, row) => {
          const carrier = carriers.find((item) => item.code === row.carrier);
          if (!carrier) return row.carrier || t('shippingMethods.noCarrier');
          const service = carrier.services.find((item) => item.code === row.service);
          return service ? `${carrier.name}: ${service.name}` : carrier.name;
        },
      },
      { field: 'is_active', headerName: t('shippingMethods.active'), type: 'boolean', width: 100 },
      {
        field: 'actions',
        type: 'actions',
        width: 90,
        getActions: ({ row }) =>
          editable
            ? [
                <GridActionsCellItem key="edit" icon={<EditIcon />} label={t('common.edit')} onClick={() => open(row)} />,
                <GridActionsCellItem key="delete" icon={<DeleteOutlineOutlinedIcon />} label={t('common.delete')} onClick={() => void remove(row)} />,
              ]
            : [],
      },
    ],
    [t, currency, editable, remove, open, carriers],
  );

  return (
    <Stack spacing={2}>
      <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <Typography variant="hint">{t('shippingMethods.hint', { currency })}</Typography>
        {editable && (
          <Button variant="outlined" startIcon={<AddIcon />} onClick={() => open(null)}>
            {t('shippingMethods.create')}
          </Button>
        )}
      </Stack>
      <QueryError error={methodsQuery.error} />
      <DataGrid autoHeight hideFooter rows={methodsQuery.data ?? []} columns={columns} loading={methodsQuery.isFetching} disableRowSelectionOnClick />
      <FormDialog
        open={editing !== undefined}
        onClose={() => setEditing(undefined)}
        title={editing ? t('shippingMethods.edit') : t('shippingMethods.create')}
        submitDisabled={!form.name.trim() || form.price === '' || (!!form.carrier && !form.service)}
        onSubmit={async () => {
          const body = { ...form, free_from: form.free_from === '' ? null : form.free_from, code: form.code || undefined };
          if (editing) await api(`${base}${editing.id}/`, { method: 'PATCH', body });
          else await api(base, { method: 'POST', body });
          await queryClient.invalidateQueries({ queryKey });
        }}
      >
        <TextField label={t('common.name')} required autoFocus value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} helperText={t('shippingMethods.nameHint')} />
        <TextField label={t('shippingMethods.code')} value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} helperText={t('shippingMethods.codeHint')} />
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField
            fullWidth
            required
            type="number"
            label={`${t('shippingMethods.price')} (${currency})`}
            value={form.price}
            onChange={(event) => setForm({ ...form, price: event.target.value })}
            slotProps={{ htmlInput: { min: 0, step: '0.01' } }}
          />
          <TextField
            fullWidth
            type="number"
            label={`${t('shippingMethods.freeFrom')} (${currency})`}
            value={form.free_from}
            onChange={(event) => setForm({ ...form, free_from: event.target.value })}
            helperText={t('shippingMethods.freeFromHint')}
            slotProps={{ htmlInput: { min: 0, step: '0.01' } }}
          />
        </Stack>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField
            select
            fullWidth
            label={t('shippingMethods.carrier')}
            value={form.carrier}
            onChange={(event) => {
              const carrier = carriers.find((item) => item.code === event.target.value);
              setForm({ ...form, carrier: event.target.value, service: carrier?.services[0]?.code ?? '' });
            }}
            helperText={t('shippingMethods.carrierHint')}
          >
            <MenuItem value="">{t('shippingMethods.noCarrier')}</MenuItem>
            {carriers.map((carrier) => (
              <MenuItem key={carrier.code} value={carrier.code}>
                {carrier.name}
              </MenuItem>
            ))}
          </TextField>
          {form.carrier && (
            <TextField
              select
              fullWidth
              required
              label={t('shippingMethods.service')}
              value={form.service}
              onChange={(event) => setForm({ ...form, service: event.target.value })}
            >
              {services.map((service) => (
                <MenuItem key={service.code} value={service.code}>
                  {service.name}
                </MenuItem>
              ))}
            </TextField>
          )}
        </Stack>
        <FormControlLabel control={<Switch checked={form.is_active} onChange={(event) => setForm({ ...form, is_active: event.target.checked })} />} label={t('shippingMethods.active')} />
      </FormDialog>
    </Stack>
  );
}
