import * as React from 'react';
import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import EditIcon from '@mui/icons-material/Edit';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { Price, Product, Variant } from '../../../api/types';
import FormDialog from '../../../components/FormDialog';
import StatusChip from '../../../components/StatusChip';
import QueryError from '../../../components/QueryError';
import { useSession } from '../../../session/SessionProvider';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { formatMoney } from '../../../utils/format';
import AttributeFields, { splitAttributes, useStoreAttributes } from './AttributeFields';

/** Attributes are edited as `key=value` lines, e.g. `size=M`. */
function attributesToText(attributes: Record<string, string>) {
  return Object.entries(attributes)
    .map(([key, value]) => `${key}=${value}`)
    .join('\n');
}

function textToAttributes(text: string): Record<string, string> {
  return Object.fromEntries(
    text
      .split('\n')
      .map((line) => line.split('='))
      .filter(([key, value]) => key?.trim() && value !== undefined)
      .map(([key, ...value]) => [key.trim(), value.join('=').trim()]),
  );
}

function VariantDialog({
  product,
  variant,
  currency,
  open,
  onClose,
}: {
  product: Product;
  variant: Variant | null;
  currency: string;
  open: boolean;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const { organization } = useSession();
  const queryClient = useQueryClient();
  const price = variant?.prices.find((item) => item.currency === currency);
  const attributes = useStoreAttributes(product.store_id).data;
  const [form, setForm] = React.useState<{ sku: string; attributes: string; defined: Record<string, string>; amount: string }>({
    sku: '',
    attributes: '',
    defined: {},
    amount: '',
  });

  React.useEffect(() => {
    if (!open || !attributes) return;
    const { defined, other } = splitAttributes(variant?.attributes ?? {}, attributes, 'variant');
    setForm({ sku: variant?.sku ?? '', attributes: attributesToText(other), defined, amount: price?.amount ?? '' });
  }, [open, variant, price, attributes]);

  const submit = async () => {
    const body = { sku: form.sku, attributes: { ...textToAttributes(form.attributes), ...form.defined } };
    const saved = variant
      ? await api<Variant>(`/api/v1/products/variants/${variant.id}/`, { method: 'PATCH', body })
      : await api<Variant>(`/api/v1/products/${product.id}/variants/`, { method: 'POST', body });
    if (form.amount !== '') {
      const pricePath = `/api/v1/products/variants/${saved.id}/prices/`;
      if (price) await api<Price>(`${pricePath}${price.id}/`, { method: 'PATCH', body: { amount: form.amount } });
      else await api<Price>(pricePath, { method: 'POST', body: { amount: form.amount, currency } });
    }
    await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'variants', product.id] });
  };

  return (
    <FormDialog
      open={open}
      onClose={onClose}
      onSubmit={submit}
      title={variant ? t('variants.edit') : t('variants.create')}
      submitDisabled={!form.sku.trim()}
    >
      <TextField label="SKU" required autoFocus value={form.sku} onChange={(event) => setForm({ ...form, sku: event.target.value })} />
      <AttributeFields attributes={attributes ?? []} level="variant" values={form.defined} onChange={(defined) => setForm({ ...form, defined })} />
      <TextField
        label={t('variants.attributes')}
        multiline
        minRows={3}
        placeholder={'size=M\ncolor=blue'}
        helperText={t('variants.attributesHint')}
        value={form.attributes}
        onChange={(event) => setForm({ ...form, attributes: event.target.value })}
      />
      <TextField
        label={t('variants.priceIn', { currency })}
        type="number"
        value={form.amount}
        onChange={(event) => setForm({ ...form, amount: event.target.value })}
        slotProps={{ htmlInput: { min: 0, step: '0.01' } }}
        helperText={t('variants.priceHint')}
      />
    </FormDialog>
  );
}

export default function VariantsPanel({ product }: { product: Product }) {
  const { t } = useTranslation();
  const { organization, store, can } = useSession();
  const dialogs = useDialogs();
  const notifications = useNotifications();
  const queryClient = useQueryClient();
  const currency = store?.default_currency ?? 'PLN';
  const [dialog, setDialog] = React.useState<{ open: boolean; variant: Variant | null }>({ open: false, variant: null });
  const variantsQuery = useQuery({
    queryKey: ['org', organization?.id, 'variants', product.id],
    queryFn: () => api<Variant[]>(`/api/v1/products/${product.id}/variants/`),
  });
  const editable = can('manageCatalog');

  const archive = React.useCallback(
    async (variant: Variant) => {
      const confirmed = await dialogs.confirm(t('variants.archiveConfirm', { sku: variant.sku }), {
        title: t('variants.archive'),
        severity: 'error',
        okText: t('variants.archive'),
      });
      if (!confirmed) return;
      try {
        await api(`/api/v1/products/variants/${variant.id}/`, { method: 'DELETE' });
        await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'variants', product.id] });
      } catch (error) {
        notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
      }
    },
    [dialogs, notifications, queryClient, organization?.id, product.id, t],
  );

  const columns = React.useMemo<GridColDef<Variant>[]>(
    () => [
      { field: 'sku', headerName: 'SKU', width: 160 },
      {
        field: 'attributes',
        headerName: t('variants.attributes'),
        flex: 1,
        minWidth: 180,
        sortable: false,
        valueGetter: (_, row) => Object.entries(row.attributes).map(([key, value]) => `${key}: ${value}`).join(', '),
      },
      {
        field: 'price',
        headerName: t('variants.price'),
        width: 140,
        sortable: false,
        valueGetter: (_, row) => row.prices.find((price) => price.currency === currency)?.amount ?? null,
        valueFormatter: (value: string | null) => (value === null ? t('variants.noPrice') : formatMoney(value, currency)),
      },
      { field: 'status', headerName: t('common.status'), width: 130, renderCell: ({ value }) => <StatusChip kind="product" value={value} /> },
      {
        field: 'actions',
        type: 'actions',
        width: 90,
        getActions: ({ row }) =>
          editable
            ? [
                <GridActionsCellItem key="edit" icon={<EditIcon />} label={t('common.edit')} onClick={() => setDialog({ open: true, variant: row })} />,
                <GridActionsCellItem
                  key="archive"
                  icon={<ArchiveOutlinedIcon />}
                  label={t('variants.archive')}
                  disabled={row.status === 'archived'}
                  onClick={() => void archive(row)}
                />,
              ]
            : [],
      },
    ],
    [t, currency, editable, archive],
  );

  return (
    <Stack spacing={2}>
      <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <Typography variant="hint">{t('variants.hint')}</Typography>
        {editable && (
          <Button startIcon={<AddIcon />} variant="outlined" onClick={() => setDialog({ open: true, variant: null })}>
            {t('variants.create')}
          </Button>
        )}
      </Stack>
      <QueryError error={variantsQuery.error} />
      <DataGrid
        autoHeight
        rows={variantsQuery.data ?? []}
        columns={columns}
        loading={variantsQuery.isFetching}
        hideFooter={(variantsQuery.data?.length ?? 0) <= 25}
        disableRowSelectionOnClick
      />
      <VariantDialog
        product={product}
        variant={dialog.variant}
        currency={currency}
        open={dialog.open}
        onClose={() => setDialog({ open: false, variant: null })}
      />
    </Stack>
  );
}
