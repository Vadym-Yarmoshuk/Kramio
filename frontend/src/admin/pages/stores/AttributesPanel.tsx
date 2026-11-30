import * as React from 'react';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import FormControlLabel from '@mui/material/FormControlLabel';
import IconButton from '@mui/material/IconButton';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import Switch from '@mui/material/Switch';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import ArrowDownwardIcon from '@mui/icons-material/ArrowDownward';
import ArrowUpwardIcon from '@mui/icons-material/ArrowUpward';
import CloseIcon from '@mui/icons-material/Close';
import DeleteOutlineOutlinedIcon from '@mui/icons-material/DeleteOutlineOutlined';
import EditIcon from '@mui/icons-material/Edit';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { ProductAttribute, Store } from '../../../api/types';
import FormDialog from '../../../components/FormDialog';
import QueryError from '../../../components/QueryError';
import { useSession } from '../../../session/SessionProvider';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { useStoreAttributes } from '../products/AttributeFields';

interface ValueRow {
  id?: string | null;
  value: string;
}

const empty = { code: '', name: '', level: 'variant' as 'variant' | 'product', filterable: true, values: [] as ValueRow[] };

/** The store's product attributes (size, colour, brand) and their allowed values, in order. */
export default function AttributesPanel({ store, editable }: { store: Store; editable: boolean }) {
  const { t } = useTranslation();
  const { organization, can } = useSession();
  const queryClient = useQueryClient();
  const dialogs = useDialogs();
  const notifications = useNotifications();
  const base = `/api/v1/stores/${store.id}/attributes/`;
  const attributesQuery = useStoreAttributes(store.id);
  const [editing, setEditing] = React.useState<ProductAttribute | null | undefined>(undefined);
  const [form, setForm] = React.useState(empty);
  const canEdit = editable && can('manageCatalog');
  const refresh = React.useCallback(
    () => queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'attributes', store.id] }),
    [queryClient, organization?.id, store.id],
  );

  const open = React.useCallback((attribute: ProductAttribute | null) => {
    setForm(
      attribute
        ? {
            code: attribute.code ?? '',
            name: attribute.name,
            level: attribute.level ?? 'variant',
            filterable: attribute.filterable ?? true,
            values: (attribute.values ?? []).map((item) => ({ id: item.id, value: item.value })),
          }
        : empty,
    );
    setEditing(attribute);
  }, []);

  const remove = React.useCallback(
    async (attribute: ProductAttribute) => {
      if (!(await dialogs.confirm(t('attributes.deleteConfirm', { name: attribute.name }), { severity: 'error', okText: t('common.delete') }))) return;
      try {
        await api(`${base}${attribute.id}/`, { method: 'DELETE' });
        await refresh();
      } catch (error) {
        notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
      }
    },
    [base, dialogs, notifications, refresh, t],
  );

  const columns = React.useMemo<GridColDef<ProductAttribute>[]>(
    () => [
      { field: 'name', headerName: t('common.name'), flex: 1, minWidth: 140 },
      { field: 'code', headerName: t('attributes.code'), width: 130 },
      { field: 'level', headerName: t('attributes.level'), width: 130, valueFormatter: (value: string) => t(`attributes.levels.${value}`) },
      {
        field: 'values',
        headerName: t('attributes.values'),
        flex: 2,
        minWidth: 200,
        valueGetter: (_value, row) => (row.values ?? []).map((item) => item.value).join(', '),
      },
      { field: 'filterable', headerName: t('attributes.filterable'), type: 'boolean', width: 110 },
      {
        field: 'actions',
        type: 'actions',
        width: 90,
        getActions: ({ row }) =>
          canEdit
            ? [
                <GridActionsCellItem key="edit" icon={<EditIcon />} label={t('common.edit')} onClick={() => open(row)} />,
                <GridActionsCellItem key="delete" icon={<DeleteOutlineOutlinedIcon />} label={t('common.delete')} onClick={() => void remove(row)} />,
              ]
            : [],
      },
    ],
    [t, canEdit, open, remove],
  );

  const setValue = (index: number, value: string) =>
    setForm({ ...form, values: form.values.map((row, i) => (i === index ? { ...row, value } : row)) });
  const move = (index: number, by: number) => {
    const values = [...form.values];
    const [row] = values.splice(index, 1);
    values.splice(index + by, 0, row);
    setForm({ ...form, values });
  };

  return (
    <Stack spacing={2}>
      <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <Typography variant="hint">{t('attributes.hint')}</Typography>
        {canEdit && (
          <Button variant="outlined" startIcon={<AddIcon />} onClick={() => open(null)}>
            {t('attributes.create')}
          </Button>
        )}
      </Stack>
      <QueryError error={attributesQuery.error} />
      <DataGrid autoHeight hideFooter rows={attributesQuery.data ?? []} columns={columns} loading={attributesQuery.isFetching} disableRowSelectionOnClick />
      <FormDialog
        open={editing !== undefined}
        onClose={() => setEditing(undefined)}
        title={editing ? t('attributes.edit') : t('attributes.create')}
        submitDisabled={!form.name.trim() || !form.code.trim() || form.values.some((row) => !row.value.trim())}
        onSubmit={async () => {
          const body = { ...form, values: form.values.map((row) => ({ id: row.id ?? null, value: row.value })) };
          if (editing) await api(`${base}${editing.id}/`, { method: 'PATCH', body: { name: body.name, filterable: body.filterable, values: body.values } });
          else await api(base, { method: 'POST', body });
          await refresh();
        }}
      >
        <TextField label={t('common.name')} required autoFocus value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} helperText={t('attributes.nameHint')} />
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField
            fullWidth
            required
            label={t('attributes.code')}
            disabled={!!editing}
            value={form.code}
            onChange={(event) => setForm({ ...form, code: event.target.value })}
            helperText={t('attributes.codeHint')}
          />
          <TextField
            select
            fullWidth
            label={t('attributes.level')}
            disabled={!!editing}
            value={form.level}
            onChange={(event) => setForm({ ...form, level: event.target.value as 'variant' | 'product' })}
          >
            <MenuItem value="variant">{t('attributes.levels.variant')}</MenuItem>
            <MenuItem value="product">{t('attributes.levels.product')}</MenuItem>
          </TextField>
        </Stack>
        <FormControlLabel
          control={<Switch checked={form.filterable} onChange={(event) => setForm({ ...form, filterable: event.target.checked })} />}
          label={t('attributes.filterableHint')}
        />
        <Typography variant="subtitle2">{t('attributes.values')}</Typography>
        {form.values.length === 0 && <Typography variant="hint">{t('attributes.noValues')}</Typography>}
        {form.values.map((row, index) => (
          <Stack key={row.id ?? `new-${index}`} direction="row" spacing={1} sx={{ alignItems: 'center' }}>
            <TextField
              size="small"
              fullWidth
              label={t('attributes.value', { number: index + 1 })}
              value={row.value}
              onChange={(event) => setValue(index, event.target.value)}
            />
            {row.id && <Chip size="small" variant="outlined" label={t('attributes.saved')} />}
            <IconButton aria-label={t('attributes.up')} disabled={index === 0} onClick={() => move(index, -1)}>
              <ArrowUpwardIcon fontSize="small" />
            </IconButton>
            <IconButton aria-label={t('attributes.down')} disabled={index === form.values.length - 1} onClick={() => move(index, 1)}>
              <ArrowDownwardIcon fontSize="small" />
            </IconButton>
            <IconButton aria-label={t('attributes.removeValue')} onClick={() => setForm({ ...form, values: form.values.filter((_, i) => i !== index) })}>
              <CloseIcon fontSize="small" />
            </IconButton>
          </Stack>
        ))}
        <Button size="small" startIcon={<AddIcon />} sx={{ alignSelf: 'start' }} onClick={() => setForm({ ...form, values: [...form.values, { value: '' }] })}>
          {t('attributes.addValue')}
        </Button>
        <Typography variant="caption">{t('attributes.renameHint')}</Typography>
      </FormDialog>
    </Stack>
  );
}
