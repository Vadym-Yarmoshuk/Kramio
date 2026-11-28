import * as React from 'react';
import Button from '@mui/material/Button';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import AddIcon from '@mui/icons-material/Add';
import SettingsOutlinedIcon from '@mui/icons-material/SettingsOutlined';
import OpenInNewRoundedIcon from '@mui/icons-material/OpenInNewRounded';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { Store, StoreStatus } from '../../api/types';
import PageContainer from '../../layout/dashboard/PageContainer';
import FormDialog from '../../components/FormDialog';
import StatusChip from '../../components/StatusChip';
import { useSession } from '../../session/SessionProvider';

const emptyStore = { name: '', slug: '', default_currency: 'PLN', default_locale: 'pl-PL', timezone: 'Europe/Warsaw', status: 'draft' as StoreStatus };

export default function StoresPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { organization, stores, store: currentStore, selectStore, can } = useSession();
  const [creating, setCreating] = React.useState(false);
  const [form, setForm] = React.useState(emptyStore);
  const editable = can('manageStores');

  const openCreate = () => {
    setForm(emptyStore);
    setCreating(true);
  };

  const columns = React.useMemo<GridColDef<Store>[]>(
    () => [
      { field: 'name', headerName: t('common.name'), flex: 1, minWidth: 180 },
      { field: 'slug', headerName: t('common.slug'), width: 160 },
      { field: 'default_currency', headerName: t('stores.currency'), width: 110 },
      { field: 'default_locale', headerName: t('stores.locale'), width: 110 },
      { field: 'timezone', headerName: t('stores.timezone'), width: 170 },
      { field: 'status', headerName: t('common.status'), width: 130, renderCell: ({ value }) => <StatusChip kind="store" value={value} /> },
      {
        field: 'actions',
        type: 'actions',
        width: 100,
        getActions: ({ row }) => [
          ...(row.status === 'active'
            ? [<GridActionsCellItem key="open" icon={<OpenInNewRoundedIcon />} label={t('layout.openStorefront')} onClick={() => window.open(row.storefront_url, '_blank', 'noopener')} />]
            : []),
          <GridActionsCellItem key="settings" icon={<SettingsOutlinedIcon />} label={t('storeSettings.title')} onClick={() => void navigate(`/stores/${row.id}`)} />,
        ],
      },
    ],
    [t, navigate],
  );

  return (
    <PageContainer
      title={t('stores.title')}
      breadcrumbs={[{ title: t('stores.title') }]}
      actions={
        editable && (
          <Button variant="contained" startIcon={<AddIcon />} onClick={openCreate}>
            {t('stores.create')}
          </Button>
        )
      }
    >
      <DataGrid
        autoHeight
        rows={stores}
        columns={columns}
        disableRowSelectionOnClick
        rowSelectionModel={{ type: 'include', ids: new Set(currentStore ? [currentStore.id] : []) }}
        onRowClick={({ row }) => {
          selectStore(row.id);
          void navigate(`/stores/${row.id}`);
        }}
        sx={{ '& .MuiDataGrid-row:hover': { cursor: 'pointer' } }}
      />
      <FormDialog
        open={creating}
        onClose={() => setCreating(false)}
        title={t('stores.create')}
        submitDisabled={!form.name.trim()}
        onSubmit={async () => {
          const saved = await api<Store>('/api/v1/stores/', { method: 'POST', body: form });
          await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'stores'] });
          selectStore(saved.id);
          void navigate(`/stores/${saved.id}`);
        }}
      >
        <TextField label={t('common.name')} required autoFocus value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
        <TextField label={t('common.slug')} value={form.slug} helperText={t('stores.slugHint')} onChange={(event) => setForm({ ...form, slug: event.target.value })} />
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField
            fullWidth
            label={t('stores.currency')}
            value={form.default_currency}
            helperText={t('stores.currencyHint')}
            slotProps={{ htmlInput: { maxLength: 3 } }}
            onChange={(event) => setForm({ ...form, default_currency: event.target.value.toUpperCase() })}
          />
          <TextField fullWidth label={t('stores.locale')} value={form.default_locale} onChange={(event) => setForm({ ...form, default_locale: event.target.value })} />
        </Stack>
        <TextField label={t('stores.timezone')} value={form.timezone} onChange={(event) => setForm({ ...form, timezone: event.target.value })} />
        <TextField select label={t('common.status')} value={form.status} helperText={t('stores.statusHint')} onChange={(event) => setForm({ ...form, status: event.target.value as StoreStatus })}>
          {(['draft', 'active', 'suspended'] as StoreStatus[]).map((status) => (
            <MenuItem key={status} value={status}>
              {t(`status.store.${status}`)}
            </MenuItem>
          ))}
        </TextField>
      </FormDialog>
    </PageContainer>
  );
}
