import * as React from 'react';
import Autocomplete from '@mui/material/Autocomplete';
import Button from '@mui/material/Button';
import FormControlLabel from '@mui/material/FormControlLabel';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import Switch from '@mui/material/Switch';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import TuneIcon from '@mui/icons-material/Tune';
import EditIcon from '@mui/icons-material/EditOutlined';
import FileDownloadIcon from '@mui/icons-material/FileDownloadOutlined';
import FileUploadIcon from '@mui/icons-material/FileUploadOutlined';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../api/client';
import type { StockItem, StockMovement, Warehouse } from '../../api/types';
import PageContainer from '../../layout/dashboard/PageContainer';
import FormDialog from '../../components/FormDialog';
import CsvExportDialog from '../components/CsvExportDialog';
import CsvImportDialog from '../components/CsvImportDialog';
import QueryError from '../../components/QueryError';
import { useSession } from '../../session/SessionProvider';
import { formatDateTime } from '../../utils/format';

interface InventoryVariant {
  id: string;
  sku: string;
  product: string;
  product_type: string;
}

interface AdjustTarget {
  warehouse_id: string;
  variant_id: string;
  label: string;
}

function AdjustDialog({ target, warehouses, onClose }: { target: AdjustTarget | null | undefined; warehouses: Warehouse[]; onClose: () => void }) {
  const { t } = useTranslation();
  const { organization, store } = useSession();
  const queryClient = useQueryClient();
  const [form, setForm] = React.useState({ warehouse_id: '', variant_id: '', delta: '', reason: '' });
  const [search, setSearch] = React.useState('');
  const variantsQuery = useQuery({
    queryKey: ['org', organization?.id, 'inventory', 'variants', store?.id, search],
    queryFn: () => api<InventoryVariant[]>(withQuery('/api/v1/inventory/variants/', { store_id: store?.id, search })),
    enabled: target === null,
  });
  const variants = (variantsQuery.data ?? []).map((variant) => ({ id: variant.id, label: `${variant.product} · ${variant.sku}` }));

  React.useEffect(() => {
    if (target !== undefined) {
      setForm({ warehouse_id: target?.warehouse_id ?? warehouses[0]?.id ?? '', variant_id: target?.variant_id ?? '', delta: '', reason: '' });
    }
  }, [target, warehouses]);

  return (
    <FormDialog
      open={target !== undefined}
      onClose={onClose}
      title={t('inventory.adjust')}
      submitDisabled={!form.warehouse_id || !form.variant_id || !Number(form.delta) || !form.reason.trim()}
      onSubmit={async () => {
        await api('/api/v1/inventory/adjustments/', { method: 'POST', body: { ...form, delta: Number(form.delta) } });
        await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'inventory'] });
      }}
    >
      {target ? (
        <Typography>{target.label}</Typography>
      ) : (
        <>
          <TextField select label={t('inventory.warehouse')} value={form.warehouse_id} onChange={(event) => setForm({ ...form, warehouse_id: event.target.value })}>
            {warehouses.map((warehouse) => (
              <MenuItem key={warehouse.id} value={warehouse.id}>
                {warehouse.name}
              </MenuItem>
            ))}
          </TextField>
          <Autocomplete
            options={variants}
            loading={variantsQuery.isFetching}
            filterOptions={(options) => options}
            onInputChange={(_, value) => setSearch(value)}
            onChange={(_, value) => setForm({ ...form, variant_id: value?.id ?? '' })}
            renderInput={(params) => <TextField {...params} label={t('orders.variant')} />}
          />
        </>
      )}
      <TextField
        label={t('inventory.delta')}
        type="number"
        required
        value={form.delta}
        helperText={t('inventory.deltaHint')}
        onChange={(event) => setForm({ ...form, delta: event.target.value })}
      />
      <TextField label={t('inventory.reason')} required value={form.reason} onChange={(event) => setForm({ ...form, reason: event.target.value })} />
    </FormDialog>
  );
}

type WarehouseTarget = Warehouse | 'new';

/** Create or edit a warehouse: name, priority for orders and whether it sells (plan U3.6). */
function WarehouseDialog({ target, onClose, onSaved }: { target: WarehouseTarget | null; onClose: () => void; onSaved: () => Promise<void> }) {
  // A new form for every opened warehouse, so its fields start from that warehouse.
  if (target === null) return null;
  return <WarehouseForm key={target === 'new' ? 'new' : target.id} target={target} onClose={onClose} onSaved={onSaved} />;
}

function WarehouseForm({ target, onClose, onSaved }: { target: WarehouseTarget; onClose: () => void; onSaved: () => Promise<void> }) {
  const { t } = useTranslation();
  const existing = target === 'new' ? null : target;
  const [form, setForm] = React.useState(() => ({
    name: existing?.name ?? '',
    priority: String(existing?.priority ?? 100),
    sellable: existing?.sellable ?? true,
  }));

  return (
    <FormDialog
      open
      onClose={onClose}
      title={existing ? t('inventory.editWarehouse') : t('inventory.createWarehouse')}
      submitDisabled={!form.name.trim() || form.priority === ''}
      onSubmit={async () => {
        const body = { name: form.name, priority: Number(form.priority), sellable: form.sellable };
        await api(existing ? `/api/v1/warehouses/${existing.id}/` : '/api/v1/warehouses/', { method: existing ? 'PATCH' : 'POST', body });
        await onSaved();
      }}
    >
      <TextField label={t('common.name')} required autoFocus value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
      <TextField
        label={t('inventory.priority')}
        required
        value={form.priority}
        onChange={(event) => setForm({ ...form, priority: event.target.value.replace(/[^0-9]/g, '') })}
        helperText={t('inventory.priorityHint')}
        slotProps={{ htmlInput: { inputMode: 'numeric', maxLength: 4 } }}
      />
      <FormControlLabel
        control={<Switch checked={form.sellable} onChange={(event) => setForm({ ...form, sellable: event.target.checked })} />}
        label={t('inventory.sellable')}
      />
      <Typography variant="hint">{t('inventory.sellableHint')}</Typography>
    </FormDialog>
  );
}

export default function InventoryPage() {
  const { t } = useTranslation();
  const { organization, can } = useSession();
  const queryClient = useQueryClient();
  const [tab, setTab] = React.useState(0);
  const [adjusting, setAdjusting] = React.useState<AdjustTarget | null | undefined>(undefined);
  const [editingWarehouse, setEditingWarehouse] = React.useState<WarehouseTarget | null>(null);
  const [exporting, setExporting] = React.useState(false);
  const [importing, setImporting] = React.useState(false);
  const [importReason, setImportReason] = React.useState('');
  const key = ['org', organization?.id, 'inventory'];
  const stockQuery = useQuery({ queryKey: [...key, 'items'], queryFn: () => api<StockItem[]>('/api/v1/inventory/items/') });
  const movementsQuery = useQuery({ queryKey: [...key, 'movements'], queryFn: () => api<StockMovement[]>('/api/v1/inventory/movements/'), enabled: tab === 1 });
  const warehousesQuery = useQuery({ queryKey: [...key, 'warehouses'], queryFn: () => api<Warehouse[]>('/api/v1/warehouses/') });
  const warehouses = warehousesQuery.data ?? [];

  const stockColumns = React.useMemo<GridColDef<StockItem>[]>(
    () => [
      { field: 'product', headerName: t('orders.product'), flex: 1, minWidth: 180 },
      { field: 'sku', headerName: 'SKU', width: 150 },
      { field: 'warehouse', headerName: t('inventory.warehouse'), width: 160 },
      { field: 'quantity', headerName: t('inventory.onHand'), type: 'number', width: 120 },
      { field: 'reserved_quantity', headerName: t('inventory.reserved'), type: 'number', width: 120 },
      { field: 'available', headerName: t('inventory.available'), type: 'number', width: 120, valueGetter: (_, row) => row.quantity - row.reserved_quantity },
      {
        field: 'actions',
        type: 'actions',
        width: 60,
        getActions: ({ row }) =>
          can('adjustStock')
            ? [
                <GridActionsCellItem
                  key="adjust"
                  icon={<TuneIcon />}
                  label={t('inventory.adjust')}
                  onClick={() => setAdjusting({ warehouse_id: row.warehouse_id, variant_id: row.variant_id, label: `${row.product} · ${row.sku} · ${row.warehouse}` })}
                />,
              ]
            : [],
      },
    ],
    [t, can],
  );
  const movementColumns = React.useMemo<GridColDef<StockMovement>[]>(
    () => [
      { field: 'created_at', headerName: t('common.created'), width: 170, valueFormatter: (value: string) => formatDateTime(value) },
      { field: 'product', headerName: t('orders.product'), flex: 1, minWidth: 160 },
      { field: 'sku', headerName: 'SKU', width: 140 },
      { field: 'warehouse', headerName: t('inventory.warehouse'), width: 140 },
      { field: 'delta', headerName: t('inventory.delta'), type: 'number', width: 100 },
      { field: 'reason', headerName: t('inventory.reason'), flex: 1, minWidth: 160 },
      { field: 'created_by', headerName: t('inventory.by'), width: 180 },
    ],
    [t],
  );
  const warehouseColumns = React.useMemo<GridColDef<Warehouse>[]>(
    () => [
      { field: 'name', headerName: t('common.name'), flex: 1, minWidth: 160 },
      { field: 'priority', headerName: t('inventory.priority'), type: 'number', width: 110 },
      { field: 'sellable', headerName: t('inventory.sellable'), width: 120, valueFormatter: (value: boolean) => (value ? t('common.yes') : t('common.no')) },
      { field: 'slug', headerName: t('common.slug'), width: 180 },
      { field: 'created_at', headerName: t('common.created'), width: 170, valueFormatter: (value: string) => formatDateTime(value) },
      {
        field: 'actions',
        type: 'actions',
        width: 60,
        getActions: ({ row }) =>
          can('manageWarehouses') ? [<GridActionsCellItem key="edit" icon={<EditIcon />} label={t('inventory.editWarehouse')} onClick={() => setEditingWarehouse(row)} />] : [],
      },
    ],
    [t, can],
  );

  return (
    <PageContainer
      title={t('inventory.title')}
      breadcrumbs={[{ title: t('inventory.title') }]}
      actions={
        <Stack direction="row" spacing={1}>
          <Button variant="outlined" startIcon={<FileDownloadIcon />} onClick={() => setExporting(true)}>
            {t('csv.export')}
          </Button>
          {can('adjustStock') && (
            <Button
              variant="outlined"
              startIcon={<FileUploadIcon />}
              onClick={() => {
                setImportReason('');
                setImporting(true);
              }}
              disabled={!warehouses.length}
            >
              {t('csv.import')}
            </Button>
          )}
          {can('manageWarehouses') && (
            <Button variant="outlined" startIcon={<AddIcon />} onClick={() => setEditingWarehouse('new')}>
              {t('inventory.createWarehouse')}
            </Button>
          )}
          {can('adjustStock') && (
            <Button variant="contained" startIcon={<TuneIcon />} onClick={() => setAdjusting(null)} disabled={!warehouses.length}>
              {t('inventory.adjust')}
            </Button>
          )}
        </Stack>
      }
    >
      <Stack spacing={2}>
        <Tabs value={tab} onChange={(_, value: number) => setTab(value)}>
          <Tab label={t('inventory.tabs.stock')} />
          <Tab label={t('inventory.tabs.movements')} />
          <Tab label={t('inventory.tabs.warehouses')} />
        </Tabs>
        <QueryError error={stockQuery.error ?? movementsQuery.error ?? warehousesQuery.error} />
        {tab === 0 && <DataGrid autoHeight rows={stockQuery.data ?? []} columns={stockColumns} loading={stockQuery.isFetching} disableRowSelectionOnClick />}
        {tab === 1 && <DataGrid autoHeight rows={movementsQuery.data ?? []} columns={movementColumns} loading={movementsQuery.isFetching} disableRowSelectionOnClick />}
        {tab === 2 && <DataGrid autoHeight rows={warehouses} columns={warehouseColumns} loading={warehousesQuery.isFetching} disableRowSelectionOnClick />}
      </Stack>
      <AdjustDialog target={adjusting} warehouses={warehouses} onClose={() => setAdjusting(undefined)} />
      <CsvExportDialog
        open={exporting}
        onClose={() => setExporting(false)}
        title={t('csv.exportStock')}
        url="/api/v1/exchange/stock/export/"
        params={{}}
        filename="stock.csv"
      />
      <CsvImportDialog
        open={importing}
        onClose={() => setImporting(false)}
        title={t('csv.importStock')}
        help={t('csv.stockHelp')}
        url="/api/v1/exchange/stock/import/"
        fields={{ reason: importReason }}
        onImported={() => void queryClient.invalidateQueries({ queryKey: key })}
      >
        <TextField label={t('csv.reason')} value={importReason} onChange={(event) => setImportReason(event.target.value)} />
      </CsvImportDialog>
      <WarehouseDialog
        target={editingWarehouse}
        onClose={() => setEditingWarehouse(null)}
        onSaved={() => queryClient.invalidateQueries({ queryKey: key })}
      />
    </PageContainer>
  );
}
