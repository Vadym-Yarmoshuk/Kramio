import * as React from 'react';
import Button from '@mui/material/Button';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import AddIcon from '@mui/icons-material/Add';
import FileDownloadIcon from '@mui/icons-material/FileDownloadOutlined';
import FileUploadIcon from '@mui/icons-material/FileUploadOutlined';
import { DataGrid, gridClasses, type GridColDef, type GridPaginationModel } from '@mui/x-data-grid';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../../api/client';
import type { Paginated, Product, ProductType } from '../../../api/types';
import PageContainer from '../../../layout/dashboard/PageContainer';
import StatusChip from '../../../components/StatusChip';
import QueryError from '../../../components/QueryError';
import FormDialog from '../../../components/FormDialog';
import CsvExportDialog from '../../components/CsvExportDialog';
import CsvImportDialog from '../../components/CsvImportDialog';
import { useSession } from '../../../session/SessionProvider';
import { formatDate } from '../../../utils/format';

function CreateProductDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { store, organization } = useSession();
  const [form, setForm] = React.useState({ name: '', product_type: 'physical' as ProductType, description: '' });

  React.useEffect(() => {
    if (open) setForm({ name: '', product_type: 'physical', description: '' });
  }, [open]);

  return (
    <FormDialog
      open={open}
      onClose={onClose}
      title={t('products.create')}
      submitLabel={t('common.create')}
      submitDisabled={!form.name.trim()}
      onSubmit={async () => {
        const product = await api<Product>('/api/v1/products/', { method: 'POST', body: { ...form, store_id: store?.id } });
        await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'products'] });
        void navigate(`/products/${product.id}`);
      }}
    >
      <TextField label={t('common.name')} required autoFocus value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
      <TextField
        select
        label={t('products.type')}
        value={form.product_type}
        onChange={(event) => setForm({ ...form, product_type: event.target.value as ProductType })}
      >
        <MenuItem value="physical">{t('products.types.physical')}</MenuItem>
        <MenuItem value="digital">{t('products.types.digital')}</MenuItem>
      </TextField>
      <TextField
        label={t('common.description')}
        multiline
        minRows={3}
        value={form.description}
        onChange={(event) => setForm({ ...form, description: event.target.value })}
      />
    </FormDialog>
  );
}

export default function ProductsPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { organization, store, can } = useSession();
  const [pagination, setPagination] = React.useState<GridPaginationModel>({ page: 0, pageSize: 20 });
  const [search, setSearch] = React.useState('');
  const [debouncedSearch, setDebouncedSearch] = React.useState('');
  const [creating, setCreating] = React.useState(false);
  const [exporting, setExporting] = React.useState(false);
  const [importing, setImporting] = React.useState(false);
  const queryClient = useQueryClient();

  React.useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search);
      setPagination((current) => ({ ...current, page: 0 }));
    }, 350);
    return () => clearTimeout(timer);
  }, [search]);

  const productsQuery = useQuery({
    queryKey: ['org', organization?.id, 'products', store?.id, pagination, debouncedSearch],
    queryFn: () =>
      api<Paginated<Product>>(
        withQuery('/api/v1/products/', {
          store_id: store?.id,
          page: pagination.page + 1,
          page_size: pagination.pageSize,
          search: debouncedSearch,
        }),
      ),
    enabled: !!store,
    placeholderData: keepPreviousData,
  });

  const columns = React.useMemo<GridColDef<Product>[]>(
    () => [
      { field: 'name', headerName: t('common.name'), flex: 1, minWidth: 200 },
      { field: 'slug', headerName: t('common.slug'), width: 180 },
      {
        field: 'product_type',
        headerName: t('products.type'),
        width: 130,
        valueFormatter: (value: ProductType) => t(`products.types.${value}`),
      },
      {
        field: 'categories',
        headerName: t('nav.categories'),
        width: 200,
        sortable: false,
        valueGetter: (_, row) => row.categories.map((category) => category.name).join(', '),
      },
      {
        field: 'status',
        headerName: t('common.status'),
        width: 130,
        renderCell: ({ value }) => <StatusChip kind="product" value={value} />,
      },
      { field: 'created_at', headerName: t('common.created'), width: 140, valueFormatter: (value: string) => formatDate(value) },
    ],
    [t],
  );

  return (
    <PageContainer
      title={t('products.title')}
      breadcrumbs={[{ title: t('products.title') }]}
      actions={
        <Stack direction="row" spacing={1}>
          <Button variant="outlined" startIcon={<FileDownloadIcon />} onClick={() => setExporting(true)} disabled={!store}>
            {t('csv.export')}
          </Button>
          {can('manageCatalog') && (
            <Button variant="outlined" startIcon={<FileUploadIcon />} onClick={() => setImporting(true)} disabled={!store}>
              {t('csv.import')}
            </Button>
          )}
          {can('manageCatalog') && (
            <Button variant="contained" startIcon={<AddIcon />} onClick={() => setCreating(true)} disabled={!store}>
              {t('products.create')}
            </Button>
          )}
        </Stack>
      }
    >
      <Stack spacing={2} sx={{ flex: 1 }}>
        <TextField
          size="small"
          label={t('common.search')}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          sx={{ maxWidth: 320 }}
        />
        <QueryError error={productsQuery.error} onRetry={() => void productsQuery.refetch()} />
        <DataGrid
          rows={productsQuery.data?.results ?? []}
          rowCount={productsQuery.data?.count ?? 0}
          columns={columns}
          loading={productsQuery.isFetching}
          paginationMode="server"
          paginationModel={pagination}
          onPaginationModelChange={setPagination}
          pageSizeOptions={[10, 20, 50, 100]}
          disableColumnFilter
          disableColumnSorting
          disableRowSelectionOnClick
          onRowClick={({ row }) => void navigate(`/products/${row.id}`)}
          sx={{ [`& .${gridClasses.row}:hover`]: { cursor: 'pointer' } }}
        />
      </Stack>
      <CreateProductDialog open={creating} onClose={() => setCreating(false)} />
      <CsvExportDialog
        open={exporting}
        onClose={() => setExporting(false)}
        title={t('csv.exportProducts')}
        url="/api/v1/exchange/products/export/"
        params={{ store_id: store?.id }}
        filename={`products-${store?.slug ?? 'store'}.csv`}
      />
      <CsvImportDialog
        open={importing}
        onClose={() => setImporting(false)}
        title={t('csv.importProducts', { store: store?.name ?? '' })}
        help={t('csv.productsHelp')}
        url="/api/v1/exchange/products/import/"
        fields={{ store_id: store?.id ?? '' }}
        onImported={() => void queryClient.invalidateQueries({ queryKey: ['org', organization?.id] })}
      />
    </PageContainer>
  );
}
