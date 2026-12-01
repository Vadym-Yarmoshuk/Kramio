import * as React from 'react';
import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import AddIcon from '@mui/icons-material/Add';
import { DataGrid, gridClasses, type GridColDef } from '@mui/x-data-grid';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../../api/client';
import type { Customer } from '../../../api/types';
import PageContainer from '../../../layout/dashboard/PageContainer';
import FormDialog from '../../../components/FormDialog';
import QueryError from '../../../components/QueryError';
import { useSession } from '../../../session/SessionProvider';
import { formatDate } from '../../../utils/format';
import SavedFilters from '../../components/SavedFilters';

export const emptyCustomer = { email: '', first_name: '', last_name: '', phone: '' };

export function CustomerFields({ form, setForm }: { form: typeof emptyCustomer; setForm: (form: typeof emptyCustomer) => void }) {
  const { t } = useTranslation();
  return (
    <>
      <TextField label={t('common.email')} type="email" required value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} />
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
        <TextField fullWidth label={t('common.firstName')} value={form.first_name} onChange={(event) => setForm({ ...form, first_name: event.target.value })} />
        <TextField fullWidth label={t('common.lastName')} value={form.last_name} onChange={(event) => setForm({ ...form, last_name: event.target.value })} />
      </Stack>
      <TextField label={t('common.phone')} value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} />
    </>
  );
}

export default function CustomersPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { organization, can } = useSession();
  const [search, setSearch] = React.useState('');
  const [debounced, setDebounced] = React.useState('');
  const [creating, setCreating] = React.useState(false);
  const [form, setForm] = React.useState(emptyCustomer);

  React.useEffect(() => {
    const timer = setTimeout(() => setDebounced(search), 350);
    return () => clearTimeout(timer);
  }, [search]);

  const customersQuery = useQuery({
    queryKey: ['org', organization?.id, 'customers', debounced],
    queryFn: () => api<Customer[]>(withQuery('/api/v1/orders/customers/', { search: debounced })),
    placeholderData: keepPreviousData,
  });

  const columns = React.useMemo<GridColDef<Customer>[]>(
    () => [
      { field: 'name', headerName: t('common.name'), flex: 1, minWidth: 180, valueGetter: (_, row) => [row.first_name, row.last_name].filter(Boolean).join(' ') || '—' },
      { field: 'email', headerName: t('common.email'), flex: 1, minWidth: 220 },
      { field: 'phone', headerName: t('common.phone'), width: 160 },
      { field: 'created_at', headerName: t('common.created'), width: 140, valueFormatter: (value: string) => formatDate(value) },
    ],
    [t],
  );

  return (
    <PageContainer
      title={t('customers.title')}
      breadcrumbs={[{ title: t('customers.title') }]}
      actions={
        can('manageCustomers') && (
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={() => {
              setForm(emptyCustomer);
              setCreating(true);
            }}
          >
            {t('customers.create')}
          </Button>
        )
      }
    >
      <Stack spacing={2} sx={{ flex: 1 }}>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
          <TextField size="small" label={t('common.search')} value={search} onChange={(event) => setSearch(event.target.value)} sx={{ maxWidth: 320 }} />
          <SavedFilters list="customers" current={{ search: debounced }} onApply={(query) => setSearch(query.search ?? '')} />
        </Stack>
        <QueryError error={customersQuery.error} />
        <DataGrid
          rows={customersQuery.data ?? []}
          columns={columns}
          loading={customersQuery.isFetching}
          disableRowSelectionOnClick
          onRowClick={({ row }) => void navigate(`/customers/${row.id}`)}
          sx={{ [`& .${gridClasses.row}:hover`]: { cursor: 'pointer' } }}
        />
      </Stack>
      <FormDialog
        open={creating}
        onClose={() => setCreating(false)}
        title={t('customers.create')}
        submitLabel={t('common.create')}
        submitDisabled={!form.email}
        onSubmit={async () => {
          const customer = await api<Customer>('/api/v1/orders/customers/', { method: 'POST', body: form });
          await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'customers'] });
          void navigate(`/customers/${customer.id}`);
        }}
      >
        <CustomerFields form={form} setForm={setForm} />
      </FormDialog>
    </PageContainer>
  );
}
