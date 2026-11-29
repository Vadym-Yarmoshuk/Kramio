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
import type { DiscountCode, DiscountKind, Store } from '../../../api/types';
import FormDialog from '../../../components/FormDialog';
import QueryError from '../../../components/QueryError';
import { useSession } from '../../../session/SessionProvider';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { formatDate, formatMoney, formatNumber } from '../../../utils/format';

const KINDS: DiscountKind[] = ['percent', 'amount', 'free_shipping'];

interface DiscountForm {
  code: string;
  kind: DiscountKind;
  value: string;
  min_items_total: string;
  starts_at: string;
  ends_at: string;
  usage_limit: string;
  usage_limit_per_customer: string;
  is_active: boolean;
}

const empty: DiscountForm = {
  code: '',
  kind: 'percent',
  value: '',
  min_items_total: '',
  starts_at: '',
  ends_at: '',
  usage_limit: '',
  usage_limit_per_customer: '',
  is_active: true,
};

/** ISO date-time → value of an <input type="datetime-local"> in the browser's time zone. */
function toLocalInput(value: string | null | undefined): string {
  if (!value) return '';
  const date = new Date(value);
  const pad = (part: number) => String(part).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

const fromLocalInput = (value: string) => (value ? new Date(value).toISOString() : null);
const orNull = (value: string) => (value.trim() === '' ? null : value);

function toForm(discount: DiscountCode): DiscountForm {
  return {
    code: discount.code,
    kind: discount.kind,
    value: discount.kind === 'free_shipping' ? '' : (discount.value ?? ''),
    min_items_total: discount.min_items_total ?? '',
    starts_at: toLocalInput(discount.starts_at),
    ends_at: toLocalInput(discount.ends_at),
    usage_limit: discount.usage_limit?.toString() ?? '',
    usage_limit_per_customer: discount.usage_limit_per_customer?.toString() ?? '',
    is_active: discount.is_active ?? true,
  };
}

export default function DiscountCodesPanel({ store, editable }: { store: Store; editable: boolean }) {
  const { t } = useTranslation();
  const { organization } = useSession();
  const queryClient = useQueryClient();
  const dialogs = useDialogs();
  const notifications = useNotifications();
  const base = `/api/v1/stores/${store.id}/discount-codes/`;
  const queryKey = React.useMemo(() => ['org', organization?.id, 'discount-codes', store.id], [organization?.id, store.id]);
  const codesQuery = useQuery({ queryKey, queryFn: () => api<DiscountCode[]>(base) });
  const [editing, setEditing] = React.useState<DiscountCode | null | undefined>(undefined);
  const [form, setForm] = React.useState<DiscountForm>(empty);
  const currency = store.default_currency;

  const open = React.useCallback((discount: DiscountCode | null) => {
    setForm(discount ? toForm(discount) : empty);
    setEditing(discount);
  }, []);

  const remove = React.useCallback(
    async (discount: DiscountCode) => {
      if (!(await dialogs.confirm(t('discounts.deleteConfirm', { code: discount.code }), { severity: 'error', okText: t('common.delete') }))) return;
      try {
        await api(`${base}${discount.id}/`, { method: 'DELETE' });
        await queryClient.invalidateQueries({ queryKey });
      } catch (error) {
        notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
      }
    },
    [base, dialogs, notifications, queryClient, t, queryKey],
  );

  const describe = React.useCallback(
    (discount: DiscountCode) => {
      if (discount.kind === 'percent') return t('discounts.percentOff', { value: formatNumber(Number(discount.value)) });
      if (discount.kind === 'amount') return t('discounts.amountOff', { amount: formatMoney(discount.value, currency) });
      return t('discounts.kinds.free_shipping');
    },
    [t, currency],
  );

  const columns = React.useMemo<GridColDef<DiscountCode>[]>(
    () => [
      { field: 'code', headerName: t('discounts.code'), flex: 1, minWidth: 140 },
      { field: 'kind', headerName: t('discounts.discount'), width: 170, valueGetter: (_value, row) => describe(row) },
      {
        field: 'min_items_total',
        headerName: t('discounts.minItemsTotal'),
        width: 140,
        valueFormatter: (value: string | null) => (value === null ? '—' : formatMoney(value, currency)),
      },
      {
        field: 'times_used',
        headerName: t('discounts.used'),
        width: 110,
        valueGetter: (_value, row) => (row.usage_limit ? `${row.times_used} / ${row.usage_limit}` : String(row.times_used)),
      },
      {
        field: 'ends_at',
        headerName: t('discounts.valid'),
        width: 200,
        valueGetter: (_value, row) =>
          row.starts_at || row.ends_at ? `${row.starts_at ? formatDate(row.starts_at) : '…'} – ${row.ends_at ? formatDate(row.ends_at) : '…'}` : t('discounts.always'),
      },
      { field: 'is_active', headerName: t('discounts.active'), type: 'boolean', width: 90 },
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
    [t, currency, editable, remove, open, describe],
  );

  const set = (change: Partial<DiscountForm>) => setForm((current) => ({ ...current, ...change }));
  const needsValue = form.kind !== 'free_shipping';

  return (
    <Stack spacing={2}>
      <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <Typography variant="hint">{t('discounts.hint')}</Typography>
        {editable && (
          <Button variant="outlined" startIcon={<AddIcon />} onClick={() => open(null)}>
            {t('discounts.create')}
          </Button>
        )}
      </Stack>
      <QueryError error={codesQuery.error} />
      <DataGrid autoHeight hideFooter rows={codesQuery.data ?? []} columns={columns} loading={codesQuery.isFetching} disableRowSelectionOnClick />
      <FormDialog
        open={editing !== undefined}
        onClose={() => setEditing(undefined)}
        title={editing ? t('discounts.edit') : t('discounts.create')}
        submitDisabled={!form.code.trim() || (needsValue && form.value === '')}
        onSubmit={async () => {
          const body = {
            code: form.code,
            kind: form.kind,
            value: needsValue ? form.value : '0',
            min_items_total: orNull(form.min_items_total),
            starts_at: fromLocalInput(form.starts_at),
            ends_at: fromLocalInput(form.ends_at),
            usage_limit: orNull(form.usage_limit),
            usage_limit_per_customer: orNull(form.usage_limit_per_customer),
            is_active: form.is_active,
          };
          if (editing) await api(`${base}${editing.id}/`, { method: 'PATCH', body });
          else await api(base, { method: 'POST', body });
          await queryClient.invalidateQueries({ queryKey });
        }}
      >
        <TextField
          label={t('discounts.code')}
          required
          autoFocus
          value={form.code}
          onChange={(event) => set({ code: event.target.value.toUpperCase() })}
          helperText={t('discounts.codeHint')}
          slotProps={{ htmlInput: { maxLength: 40 } }}
        />
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField select fullWidth label={t('discounts.kind')} value={form.kind} onChange={(event) => set({ kind: event.target.value as DiscountKind })}>
            {KINDS.map((kind) => (
              <MenuItem key={kind} value={kind}>
                {t(`discounts.kinds.${kind}`)}
              </MenuItem>
            ))}
          </TextField>
          {needsValue && (
            <TextField
              fullWidth
              required
              type="number"
              label={form.kind === 'percent' ? t('discounts.percent') : `${t('discounts.amount')} (${currency})`}
              value={form.value}
              onChange={(event) => set({ value: event.target.value })}
              slotProps={{ htmlInput: { min: 0.01, max: form.kind === 'percent' ? 100 : undefined, step: '0.01' } }}
            />
          )}
        </Stack>
        <TextField
          type="number"
          label={`${t('discounts.minItemsTotal')} (${currency})`}
          value={form.min_items_total}
          onChange={(event) => set({ min_items_total: event.target.value })}
          helperText={t('discounts.minItemsTotalHint')}
          slotProps={{ htmlInput: { min: 0, step: '0.01' } }}
        />
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField
            fullWidth
            type="datetime-local"
            label={t('discounts.startsAt')}
            value={form.starts_at}
            onChange={(event) => set({ starts_at: event.target.value })}
            slotProps={{ inputLabel: { shrink: true } }}
          />
          <TextField
            fullWidth
            type="datetime-local"
            label={t('discounts.endsAt')}
            value={form.ends_at}
            onChange={(event) => set({ ends_at: event.target.value })}
            slotProps={{ inputLabel: { shrink: true } }}
          />
        </Stack>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField
            fullWidth
            type="number"
            label={t('discounts.usageLimit')}
            value={form.usage_limit}
            onChange={(event) => set({ usage_limit: event.target.value })}
            helperText={t('discounts.usageLimitHint')}
            slotProps={{ htmlInput: { min: 1, step: 1 } }}
          />
          <TextField
            fullWidth
            type="number"
            label={t('discounts.usageLimitPerCustomer')}
            value={form.usage_limit_per_customer}
            onChange={(event) => set({ usage_limit_per_customer: event.target.value })}
            helperText={t('discounts.usageLimitPerCustomerHint')}
            slotProps={{ htmlInput: { min: 1, step: 1 } }}
          />
        </Stack>
        <FormControlLabel control={<Switch checked={form.is_active} onChange={(event) => set({ is_active: event.target.checked })} />} label={t('discounts.active')} />
      </FormDialog>
    </Stack>
  );
}
