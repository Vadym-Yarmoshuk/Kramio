import * as React from 'react';
import Button from '@mui/material/Button';
import MenuItem from '@mui/material/MenuItem';
import TextField from '@mui/material/TextField';
import AddIcon from '@mui/icons-material/Add';
import EditIcon from '@mui/icons-material/Edit';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../api/client';
import type { Category } from '../../api/types';
import PageContainer from '../../layout/dashboard/PageContainer';
import FormDialog from '../../components/FormDialog';
import QueryError from '../../components/QueryError';
import StatusChip from '../../components/StatusChip';
import { useSession } from '../../session/SessionProvider';
import { useDialogs } from '../../hooks/useDialogs/useDialogs';
import useNotifications from '../../hooks/useNotifications/useNotifications';

export default function CategoriesPage() {
  const { t } = useTranslation();
  const { organization, store, can } = useSession();
  const queryClient = useQueryClient();
  const dialogs = useDialogs();
  const notifications = useNotifications();
  const queryKey = React.useMemo(() => ['org', organization?.id, 'categories', store?.id], [organization?.id, store?.id]);
  const categoriesQuery = useQuery({
    queryKey,
    queryFn: () => api<Category[]>(withQuery('/api/v1/categories/', { store_id: store?.id })),
    enabled: !!store,
  });
  const categories = categoriesQuery.data ?? [];
  const names = React.useMemo(
    () => Object.fromEntries((categoriesQuery.data ?? []).map((category) => [category.id, category.name])),
    [categoriesQuery.data],
  );
  const [editing, setEditing] = React.useState<Category | null | undefined>(undefined);
  const [form, setForm] = React.useState({ name: '', parent_id: '', description: '' });
  const editable = can('manageCatalog');

  const open = React.useCallback((category: Category | null) => {
    setForm({ name: category?.name ?? '', parent_id: category?.parent_id ?? '', description: category?.description ?? '' });
    setEditing(category);
  }, []);

  const archive = React.useCallback(
    async (category: Category) => {
      if (!(await dialogs.confirm(t('categories.archiveConfirm', { name: category.name }), { severity: 'error', okText: t('categories.archive') }))) return;
      try {
        await api(`/api/v1/categories/${category.id}/`, { method: 'DELETE' });
        await queryClient.invalidateQueries({ queryKey });
      } catch (error) {
        notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
      }
    },
    [dialogs, notifications, queryClient, t, queryKey],
  );

  const columns = React.useMemo<GridColDef<Category>[]>(
    () => [
      { field: 'name', headerName: t('common.name'), flex: 1, minWidth: 180 },
      { field: 'slug', headerName: t('common.slug'), width: 180 },
      {
        field: 'parent_id',
        headerName: t('categories.parent'),
        width: 180,
        valueFormatter: (value: string | null) => (value ? names[value] ?? '—' : '—'),
      },
      { field: 'status', headerName: t('common.status'), width: 130, renderCell: ({ value }) => <StatusChip kind="product" value={value} /> },
      {
        field: 'actions',
        type: 'actions',
        width: 90,
        getActions: ({ row }) =>
          editable
            ? [
                <GridActionsCellItem key="edit" icon={<EditIcon />} label={t('common.edit')} onClick={() => open(row)} />,
                <GridActionsCellItem key="archive" icon={<ArchiveOutlinedIcon />} label={t('categories.archive')} disabled={row.status === 'archived'} onClick={() => void archive(row)} />,
              ]
            : [],
      },
    ],
    [t, names, editable, archive, open],
  );

  return (
    <PageContainer
      title={t('categories.title')}
      breadcrumbs={[{ title: t('categories.title') }]}
      actions={
        editable && (
          <Button variant="contained" startIcon={<AddIcon />} onClick={() => open(null)} disabled={!store}>
            {t('categories.create')}
          </Button>
        )
      }
    >
      <QueryError error={categoriesQuery.error} />
      <DataGrid autoHeight rows={categories} columns={columns} loading={categoriesQuery.isFetching} disableRowSelectionOnClick />
      <FormDialog
        open={editing !== undefined}
        onClose={() => setEditing(undefined)}
        title={editing ? t('categories.edit') : t('categories.create')}
        submitDisabled={!form.name.trim()}
        onSubmit={async () => {
          const body = { ...form, parent_id: form.parent_id || null, store_id: store?.id };
          if (editing) await api(`/api/v1/categories/${editing.id}/`, { method: 'PATCH', body });
          else await api('/api/v1/categories/', { method: 'POST', body });
          await queryClient.invalidateQueries({ queryKey });
        }}
      >
        <TextField label={t('common.name')} required autoFocus value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
        <TextField select label={t('categories.parent')} value={form.parent_id} onChange={(event) => setForm({ ...form, parent_id: event.target.value })}>
          <MenuItem value="">{t('categories.noParent')}</MenuItem>
          {categories
            .filter((category) => category.id !== editing?.id && category.status === 'active')
            .map((category) => (
              <MenuItem key={category.id} value={category.id}>
                {category.name}
              </MenuItem>
            ))}
        </TextField>
        <TextField label={t('common.description')} multiline minRows={2} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
      </FormDialog>
    </PageContainer>
  );
}
