import * as React from 'react';
import Autocomplete from '@mui/material/Autocomplete';
import Button from '@mui/material/Button';
import IconButton from '@mui/material/IconButton';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import DeleteOutlineOutlinedIcon from '@mui/icons-material/DeleteOutlineOutlined';
import AddIcon from '@mui/icons-material/Add';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../../api/client';
import type { Order } from '../../../api/types';
import type { CatalogPage, CatalogVariant } from '../../../storefront/api';
import FormDialog from '../../../components/FormDialog';
import { useSession } from '../../../session/SessionProvider';
import { formatMoney } from '../../../utils/format';

interface VariantOption extends CatalogVariant {
  productName: string;
}

interface Line {
  variant: VariantOption | null;
  quantity: number;
}

export default function CreateOrderDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { store, organization } = useSession();
  const [customer, setCustomer] = React.useState({ email: '', first_name: '', last_name: '' });
  const [lines, setLines] = React.useState<Line[]>([{ variant: null, quantity: 1 }]);

  React.useEffect(() => {
    if (open) {
      setCustomer({ email: '', first_name: '', last_name: '' });
      setLines([{ variant: null, quantity: 1 }]);
    }
  }, [open]);

  // The public catalog lists exactly the sellable variants: active, priced in the store currency.
  const catalogQuery = useQuery({
    queryKey: ['org', organization?.id, 'order-variants', store?.id],
    queryFn: () => api<CatalogPage>(withQuery(`/api/v1/storefront/stores/${store?.id}/products/`, { page_size: 100 })),
    enabled: open && !!store,
  });
  const options = React.useMemo<VariantOption[]>(
    () =>
      (catalogQuery.data?.results ?? []).flatMap((product) =>
        product.variants.map((variant) => ({ ...variant, productName: product.name })),
      ),
    [catalogQuery.data],
  );
  const total = lines.reduce((sum, line) => sum + (line.variant ? Number(line.variant.price) * line.quantity : 0), 0);

  const submit = async () => {
    const order = await api<Order>('/api/v1/orders/', {
      method: 'POST',
      body: {
        store_id: store?.id,
        customer,
        items: lines.filter((line) => line.variant).map((line) => ({ variant_id: line.variant!.id, quantity: line.quantity })),
      },
    });
    await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'orders'] });
    void navigate(`/orders/${order.id}`);
  };

  return (
    <FormDialog
      open={open}
      onClose={onClose}
      onSubmit={submit}
      title={t('orders.createDraft')}
      submitLabel={t('common.create')}
      submitDisabled={!customer.email || !lines.some((line) => line.variant)}
      maxWidth="md"
    >
      <Typography variant="subtitle2">{t('orders.customer')}</Typography>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
        <TextField
          label={t('common.email')}
          type="email"
          required
          fullWidth
          value={customer.email}
          onChange={(event) => setCustomer({ ...customer, email: event.target.value })}
        />
        <TextField label={t('common.firstName')} fullWidth value={customer.first_name} onChange={(event) => setCustomer({ ...customer, first_name: event.target.value })} />
        <TextField label={t('common.lastName')} fullWidth value={customer.last_name} onChange={(event) => setCustomer({ ...customer, last_name: event.target.value })} />
      </Stack>
      <Typography variant="subtitle2">{t('orders.items')}</Typography>
      {lines.map((line, index) => (
        <Stack key={index} direction="row" spacing={1} sx={{ alignItems: 'center' }}>
          <Autocomplete
            sx={{ flex: 1 }}
            options={options}
            loading={catalogQuery.isFetching}
            value={line.variant}
            onChange={(_, value) => setLines(lines.map((item, i) => (i === index ? { ...item, variant: value } : item)))}
            getOptionLabel={(option) => `${option.productName} · ${option.sku} · ${formatMoney(option.price, option.currency)}`}
            getOptionDisabled={(option) => !option.available}
            isOptionEqualToValue={(option, value) => option.id === value.id}
            renderInput={(params) => <TextField {...params} label={t('orders.variant')} />}
          />
          <TextField
            type="number"
            label={t('common.quantity')}
            value={line.quantity}
            onChange={(event) =>
              setLines(lines.map((item, i) => (i === index ? { ...item, quantity: Math.max(1, Number(event.target.value) || 1) } : item)))
            }
            slotProps={{ htmlInput: { min: 1, max: 10000 } }}
            sx={{ width: 110 }}
          />
          <IconButton aria-label={t('common.remove')} onClick={() => setLines(lines.filter((_, i) => i !== index))} disabled={lines.length === 1}>
            <DeleteOutlineOutlinedIcon />
          </IconButton>
        </Stack>
      ))}
      <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <Button startIcon={<AddIcon />} onClick={() => setLines([...lines, { variant: null, quantity: 1 }])}>
          {t('orders.addItem')}
        </Button>
        <Typography sx={{ fontWeight: 700 }}>
          {t('orders.total')}: {formatMoney(total, store?.default_currency ?? 'PLN')}
        </Typography>
      </Stack>
      <Typography variant="caption" sx={{ color: 'text.secondary' }}>
        {t('orders.draftHint')}
      </Typography>
    </FormDialog>
  );
}
