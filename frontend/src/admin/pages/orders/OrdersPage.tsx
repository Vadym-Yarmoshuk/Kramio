import * as React from 'react';
import Button from '@mui/material/Button';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import AddIcon from '@mui/icons-material/Add';
import FileDownloadIcon from '@mui/icons-material/FileDownloadOutlined';
import { DataGrid, gridClasses, type GridColDef, type GridPaginationModel } from '@mui/x-data-grid';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../../api/client';
import type { BulkResult, Order, OrderStatus, Paginated, PaymentStatus } from '../../../api/types';
import PageContainer from '../../../layout/dashboard/PageContainer';
import StatusChip from '../../../components/StatusChip';
import QueryError from '../../../components/QueryError';
import { useSession } from '../../../session/SessionProvider';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { BulkBar, BulkMenu, BulkResultDialog, useBulkSelection } from '../../components/BulkActions';
import SavedFilters from '../../components/SavedFilters';
import { formatDateTime, formatMoney } from '../../../utils/format';
import CsvExportDialog from '../../components/CsvExportDialog';
import CreateOrderDialog from './CreateOrderDialog';

const ORDER_STATUSES: OrderStatus[] = ['draft', 'confirmed', 'processing', 'shipped', 'completed', 'cancelled', 'refunded'];
const PAYMENT_STATUSES: PaymentStatus[] = ['pending', 'paid', 'failed', 'cancelled', 'refunded', 'not_required'];

export default function OrdersPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { organization, store, can } = useSession();
  const [params, setParams] = useSearchParams();
  const [creating, setCreating] = React.useState(false);
  const [exporting, setExporting] = React.useState(false);
  const [range, setRange] = React.useState({ created_from: '', created_to: '' });
  const [search, setSearch] = React.useState(params.get('search') ?? '');
  const [bulkResult, setBulkResult] = React.useState<BulkResult | null>(null);
  const queryClient = useQueryClient();

  const pagination: GridPaginationModel = {
    page: Number(params.get('page') ?? 0),
    pageSize: Number(params.get('pageSize') ?? 25),
  };
  const filters = {
    status: params.get('status') ?? '',
    payment_status: params.get('payment_status') ?? '',
    search: params.get('search') ?? '',
  };
  const updateParams = React.useCallback(
    (changes: Record<string, string | number>) => {
      const next = new URLSearchParams(params);
      Object.entries(changes).forEach(([key, value]) => (value === '' ? next.delete(key) : next.set(key, String(value))));
      setParams(next, { replace: true });
    },
    [params, setParams],
  );

  // Debounce the search box so typing does not fire a request per key. After the URL
  // changes, the effect runs again and stops, because both values are then equal.
  const urlSearch = filters.search;
  React.useEffect(() => {
    const timer = setTimeout(() => {
      if (search !== urlSearch) updateParams({ search, page: 0 });
    }, 350);
    return () => clearTimeout(timer);
  }, [search, urlSearch, updateParams]);

  const ordersQuery = useQuery({
    queryKey: ['org', organization?.id, 'orders', store?.id, pagination, filters],
    queryFn: () =>
      api<Paginated<Order>>(
        withQuery('/api/v1/orders/', {
          store_id: store?.id,
          page: pagination.page + 1,
          page_size: pagination.pageSize,
          ...filters,
        }),
      ),
    enabled: !!store,
    placeholderData: keepPreviousData,
  });
  const visibleIds = React.useMemo(() => (ordersQuery.data?.results ?? []).map((order) => order.id), [ordersQuery.data]);
  const selection = useBulkSelection(visibleIds);
  const notifications = useNotifications();
  const failed = (error: Error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 6000 });
  const changeStatus = async (status: string) => {
    const result = await api<BulkResult>('/api/v1/orders/bulk/status/', { method: 'POST', body: { order_ids: selection.ids, status } });
    selection.clear();
    setBulkResult(result);
    await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'orders'] });
  };

  const columns = React.useMemo<GridColDef<Order>[]>(
    () => [
      { field: 'number', headerName: t('orders.number'), width: 130, sortable: false },
      {
        field: 'created_at',
        headerName: t('common.created'),
        width: 170,
        sortable: false,
        valueFormatter: (value: string) => formatDateTime(value),
      },
      {
        field: 'customer',
        headerName: t('orders.customer'),
        flex: 1,
        minWidth: 180,
        sortable: false,
        valueGetter: (_, row) => [row.customer.first_name, row.customer.last_name].filter(Boolean).join(' ') || row.customer.email,
      },
      {
        field: 'source',
        headerName: t('orders.source'),
        width: 120,
        sortable: false,
        valueFormatter: (value: string) => t(`orders.sources.${value}`),
      },
      {
        field: 'status',
        headerName: t('orders.status'),
        width: 140,
        sortable: false,
        renderCell: ({ value }) => <StatusChip kind="order" value={value} />,
      },
      {
        field: 'payment_status',
        headerName: t('orders.payment'),
        width: 160,
        sortable: false,
        renderCell: ({ value }) => <StatusChip kind="payment" value={value} />,
      },
      {
        field: 'total',
        headerName: t('orders.total'),
        width: 130,
        align: 'right',
        headerAlign: 'right',
        sortable: false,
        valueFormatter: (value: string, row) => formatMoney(value, row.currency),
      },
    ],
    [t],
  );

  return (
    <PageContainer
      title={t('orders.title')}
      breadcrumbs={[{ title: t('orders.title') }]}
      actions={
        can('manageOrders') && (
          <Stack direction="row" spacing={1}>
            <Button variant="outlined" startIcon={<FileDownloadIcon />} onClick={() => setExporting(true)} disabled={!store}>
              {t('csv.export')}
            </Button>
            <Button variant="contained" startIcon={<AddIcon />} onClick={() => setCreating(true)} disabled={store?.status !== 'active'}>
              {t('orders.createDraft')}
            </Button>
          </Stack>
        )
      }
    >
      <Stack spacing={2} sx={{ flex: 1 }}>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
          <TextField
            size="small"
            label={t('common.search')}
            placeholder={t('orders.searchHint')}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            sx={{ minWidth: 260 }}
          />
          <TextField
            select
            size="small"
            label={t('orders.status')}
            value={filters.status}
            onChange={(event) => updateParams({ status: event.target.value, page: 0 })}
            sx={{ minWidth: 170 }}
          >
            <MenuItem value="">{t('common.all')}</MenuItem>
            {ORDER_STATUSES.map((value) => (
              <MenuItem key={value} value={value}>
                {t(`status.order.${value}`)}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            select
            size="small"
            label={t('orders.payment')}
            value={filters.payment_status}
            onChange={(event) => updateParams({ payment_status: event.target.value, page: 0 })}
            sx={{ minWidth: 190 }}
          >
            <MenuItem value="">{t('common.all')}</MenuItem>
            {PAYMENT_STATUSES.map((value) => (
              <MenuItem key={value} value={value}>
                {t(`status.payment.${value}`)}
              </MenuItem>
            ))}
          </TextField>
          <SavedFilters
            list="orders"
            current={filters}
            onApply={(query) => {
              setSearch(query.search ?? '');
              updateParams({ status: query.status ?? '', payment_status: query.payment_status ?? '', search: query.search ?? '', page: 0 });
            }}
          />
        </Stack>
        <QueryError error={ordersQuery.error} onRetry={() => void ordersQuery.refetch()} />
        <BulkBar count={selection.ids.length} onClear={selection.clear}>
          <BulkMenu
            label={t('bulk.setStatus')}
            options={ORDER_STATUSES.filter((value) => value !== 'draft').map((value) => ({ value, label: t(`status.order.${value}`) }))}
            onChoose={(value) => void changeStatus(value).catch(failed)}
          />
        </BulkBar>
        <DataGrid
          rows={ordersQuery.data?.results ?? []}
          rowCount={ordersQuery.data?.count ?? 0}
          columns={columns}
          loading={ordersQuery.isFetching}
          paginationMode="server"
          paginationModel={pagination}
          onPaginationModelChange={(model) => updateParams({ page: model.page, pageSize: model.pageSize })}
          pageSizeOptions={[10, 25, 50, 100]}
          disableColumnFilter
          disableRowSelectionOnClick
          checkboxSelection={can('manageOrders')}
          keepNonExistentRowsSelected
          rowSelectionModel={selection.model}
          onRowSelectionModelChange={selection.setModel}
          onRowClick={({ row }) => void navigate(`/orders/${row.id}`)}
          sx={{ [`& .${gridClasses.row}:hover`]: { cursor: 'pointer' } }}
        />
      </Stack>
      <CreateOrderDialog open={creating} onClose={() => setCreating(false)} />
      <BulkResultDialog result={bulkResult} onClose={() => setBulkResult(null)} />
      <CsvExportDialog
        open={exporting}
        onClose={() => setExporting(false)}
        title={t('csv.exportOrders')}
        url="/api/v1/exchange/orders/export/"
        params={{ store_id: store?.id, status: filters.status, payment_status: filters.payment_status, ...range }}
        filename="orders.csv"
        warning={t('csv.personalData')}
      >
        <TextField
          type="date"
          label={t('csv.from')}
          value={range.created_from}
          onChange={(event) => setRange({ ...range, created_from: event.target.value })}
          slotProps={{ inputLabel: { shrink: true } }}
        />
        <TextField
          type="date"
          label={t('csv.to')}
          value={range.created_to}
          onChange={(event) => setRange({ ...range, created_to: event.target.value })}
          slotProps={{ inputLabel: { shrink: true } }}
        />
      </CsvExportDialog>
    </PageContainer>
  );
}
