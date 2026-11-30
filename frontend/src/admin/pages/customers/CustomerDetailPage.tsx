import * as React from 'react';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardActions from '@mui/material/CardActions';
import CardContent from '@mui/material/CardContent';
import Checkbox from '@mui/material/Checkbox';
import Chip from '@mui/material/Chip';
import FormControlLabel from '@mui/material/FormControlLabel';
import Grid from '@mui/material/Grid';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import { DataGrid, gridClasses, type GridColDef } from '@mui/x-data-grid';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../../api/client';
import type { Address, AddressInput, Customer, Order, Paginated } from '../../../api/types';

/** Form state: a new address, or an existing one being edited (has an id). */
type AddressForm = AddressInput & { id?: string };
import PageContainer from '../../../layout/dashboard/PageContainer';
import FormDialog from '../../../components/FormDialog';
import QueryError from '../../../components/QueryError';
import StatusChip from '../../../components/StatusChip';
import { useSession } from '../../../session/SessionProvider';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import { formatDateTime, formatMoney } from '../../../utils/format';
import { CustomerFields, emptyCustomer } from './CustomersPage';
import CustomerPrivacyActions from './CustomerPrivacyActions';
import Alert from '@mui/material/Alert';

const emptyAddress: AddressForm = {
  address_type: 'shipping',
  first_name: '',
  last_name: '',
  company: '',
  line1: '',
  line2: '',
  city: '',
  postal_code: '',
  country_code: 'PL',
  phone: '',
  is_default: false,
};

export default function CustomerDetailPage() {
  const { t } = useTranslation();
  const { customerId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const dialogs = useDialogs();
  const { organization, can } = useSession();
  const editable = can('manageCustomers');
  const base = ['org', organization?.id, 'customer', customerId];
  const customerQuery = useQuery({ queryKey: base, queryFn: () => api<Customer>(`/api/v1/orders/customers/${customerId}/`) });
  const addressesQuery = useQuery({ queryKey: [...base, 'addresses'], queryFn: () => api<Address[]>(`/api/v1/orders/customers/${customerId}/addresses/`) });
  const customer = customerQuery.data;
  const ordersQuery = useQuery({
    queryKey: [...base, 'orders'],
    queryFn: () => api<Paginated<Order>>(withQuery('/api/v1/orders/', { customer_id: customerId, page_size: 50 })),
    enabled: !!customer,
  });
  const [editingCustomer, setEditingCustomer] = React.useState(false);
  const [customerForm, setCustomerForm] = React.useState(emptyCustomer);
  const [address, setAddress] = React.useState<AddressForm | null>(null);

  const orderColumns = React.useMemo<GridColDef<Order>[]>(
    () => [
      { field: 'number', headerName: t('orders.number'), width: 130 },
      { field: 'created_at', headerName: t('common.created'), width: 170, valueFormatter: (value: string) => formatDateTime(value) },
      { field: 'store_name', headerName: t('layout.store'), flex: 1 },
      { field: 'status', headerName: t('orders.status'), width: 140, renderCell: ({ value }) => <StatusChip kind="order" value={value} /> },
      { field: 'total', headerName: t('orders.total'), width: 130, align: 'right', headerAlign: 'right', valueFormatter: (value: string, row) => formatMoney(value, row.currency) },
    ],
    [t],
  );

  const removeAddress = async (item: Address) => {
    if (!(await dialogs.confirm(t('customers.deleteAddressConfirm'), { severity: 'error', okText: t('common.delete') }))) return;
    await api(`/api/v1/orders/customers/${customerId}/addresses/${item.id}/`, { method: 'DELETE' });
    await queryClient.invalidateQueries({ queryKey: [...base, 'addresses'] });
  };

  const name = customer ? [customer.first_name, customer.last_name].filter(Boolean).join(' ') || customer.email : '…';
  return (
    <PageContainer
      title={name}
      breadcrumbs={[{ title: t('customers.title'), path: '/customers' }, { title: name }]}
      actions={
        customer && (
          <Stack direction="row" spacing={1}>
            <CustomerPrivacyActions customer={customer} />
            {editable && (
              <Button
                variant="outlined"
                onClick={() => {
                  setCustomerForm({ email: customer.email, first_name: customer.first_name, last_name: customer.last_name, phone: customer.phone });
                  setEditingCustomer(true);
                }}
              >
                {t('common.edit')}
              </Button>
            )}
          </Stack>
        )
      }
    >
      <QueryError error={customerQuery.error} />
      {customer?.anonymized_at && (
        <Alert severity="info" sx={{ mb: 2 }}>
          {t('privacy.anonymizedOn', { date: formatDateTime(customer.anonymized_at) })}
        </Alert>
      )}
      {customer && (
        <Stack spacing={3}>
          <Typography variant="hint">
            {customer.email}
            {customer.phone && ` · ${customer.phone}`}
          </Typography>
          <Stack spacing={1.5}>
            <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
              <Typography variant="h6">{t('customers.addresses')}</Typography>
              {editable && (
                <Button startIcon={<AddIcon />} onClick={() => setAddress({ ...emptyAddress, first_name: customer.first_name, last_name: customer.last_name })}>
                  {t('customers.addAddress')}
                </Button>
              )}
            </Stack>
            <Grid container spacing={2}>
              {(addressesQuery.data ?? []).map((item) => (
                <Grid key={item.id} size={{ xs: 12, sm: 6, lg: 4 }}>
                  <Card variant="outlined" sx={{ height: '100%' }}>
                    <CardContent>
                      <Stack direction="row" spacing={1} sx={{ mb: 1 }}>
                        <Chip size="small" label={t(`customers.addressTypes.${item.address_type}`)} />
                        {item.is_default && <Chip size="small" color="primary" label={t('customers.default')} />}
                      </Stack>
                      <Typography variant="body2" sx={{ whiteSpace: 'pre-line' }}>
                        {[`${item.first_name} ${item.last_name}`.trim(), item.company, item.line1, item.line2, `${item.postal_code} ${item.city}`, item.country_code]
                          .filter(Boolean)
                          .join('\n')}
                      </Typography>
                    </CardContent>
                    {editable && (
                      <CardActions>
                        <Button size="small" onClick={() => setAddress(item)}>
                          {t('common.edit')}
                        </Button>
                        <Button size="small" color="error" onClick={() => void removeAddress(item)}>
                          {t('common.delete')}
                        </Button>
                      </CardActions>
                    )}
                  </Card>
                </Grid>
              ))}
            </Grid>
            {addressesQuery.data?.length === 0 && <Typography variant="hint">{t('customers.noAddresses')}</Typography>}
          </Stack>
          <Stack spacing={1.5}>
            <Typography variant="h6">{t('customers.orders')}</Typography>
            <DataGrid
              autoHeight
              rows={ordersQuery.data?.results ?? []}
              columns={orderColumns}
              loading={ordersQuery.isFetching}
              hideFooter
              disableRowSelectionOnClick
              onRowClick={({ row }) => void navigate(`/orders/${row.id}`)}
              sx={{ [`& .${gridClasses.row}:hover`]: { cursor: 'pointer' } }}
            />
          </Stack>
        </Stack>
      )}
      <FormDialog
        open={editingCustomer}
        onClose={() => setEditingCustomer(false)}
        title={t('customers.edit')}
        onSubmit={async () => {
          const updated = await api<Customer>(`/api/v1/orders/customers/${customerId}/`, { method: 'PATCH', body: customerForm });
          queryClient.setQueryData(base, updated);
          await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'customers'] });
        }}
      >
        <CustomerFields form={customerForm} setForm={setCustomerForm} />
      </FormDialog>
      <FormDialog
        open={address !== null}
        onClose={() => setAddress(null)}
        title={address?.id ? t('customers.editAddress') : t('customers.addAddress')}
        onSubmit={async () => {
          if (!address) return;
          const path = `/api/v1/orders/customers/${customerId}/addresses/`;
          if (address.id) await api(`${path}${address.id}/`, { method: 'PATCH', body: address });
          else await api(path, { method: 'POST', body: address });
          await queryClient.invalidateQueries({ queryKey: [...base, 'addresses'] });
        }}
      >
        {address && (
          <>
            <TextField
              select
              label={t('customers.addressType')}
              value={address.address_type}
              onChange={(event) => setAddress({ ...address, address_type: event.target.value as Address['address_type'] })}
            >
              <MenuItem value="shipping">{t('customers.addressTypes.shipping')}</MenuItem>
              <MenuItem value="billing">{t('customers.addressTypes.billing')}</MenuItem>
            </TextField>
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
              <TextField fullWidth required label={t('common.firstName')} value={address.first_name} onChange={(event) => setAddress({ ...address, first_name: event.target.value })} />
              <TextField fullWidth label={t('common.lastName')} value={address.last_name} onChange={(event) => setAddress({ ...address, last_name: event.target.value })} />
            </Stack>
            <TextField label={t('address.company')} value={address.company} onChange={(event) => setAddress({ ...address, company: event.target.value })} />
            <TextField required label={t('address.line1')} value={address.line1} onChange={(event) => setAddress({ ...address, line1: event.target.value })} />
            <TextField label={t('address.line2')} value={address.line2} onChange={(event) => setAddress({ ...address, line2: event.target.value })} />
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
              <TextField required label={t('address.postalCode')} value={address.postal_code} onChange={(event) => setAddress({ ...address, postal_code: event.target.value })} />
              <TextField fullWidth required label={t('address.city')} value={address.city} onChange={(event) => setAddress({ ...address, city: event.target.value })} />
              <TextField required label={t('address.country')} value={address.country_code} slotProps={{ htmlInput: { maxLength: 2 } }} onChange={(event) => setAddress({ ...address, country_code: event.target.value.toUpperCase() })} sx={{ width: 110 }} />
            </Stack>
            <FormControlLabel control={<Checkbox checked={!!address.is_default} onChange={(event) => setAddress({ ...address, is_default: event.target.checked })} />} label={t('customers.setDefault')} />
          </>
        )}
      </FormDialog>
    </PageContainer>
  );
}
