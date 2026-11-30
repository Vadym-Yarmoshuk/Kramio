import * as React from 'react';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { DataGrid, type GridColDef, type GridPaginationModel } from '@mui/x-data-grid';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../api/client';
import type { ActivityEntry, Paginated } from '../../api/types';
import QueryError from '../../components/QueryError';
import { useSession } from '../../session/SessionProvider';
import { formatDateTime } from '../../utils/format';

const ACTIONS = ['created', 'updated', 'deleted'] as const;

const show = (value: unknown) => (value === null || value === undefined || value === '' ? '—' : typeof value === 'string' ? value : JSON.stringify(value));

/** "name: Mug → Big mug · status: draft → active" */
function summary(entry: ActivityEntry) {
  return Object.entries(entry.changes as Record<string, [unknown, unknown]>)
    .map(([field, [before, after]]) => (entry.action === 'created' ? `${field}: ${show(after)}` : `${field}: ${show(before)} → ${show(after)}`))
    .join(' · ');
}

/** Who changed what and when in the organization (owners and admins). */
export default function ActivityPanel() {
  const { t } = useTranslation();
  const { organization } = useSession();
  const [pagination, setPagination] = React.useState<GridPaginationModel>({ page: 0, pageSize: 50 });
  const [filters, setFilters] = React.useState({ object_type: '', action: '', search: '' });
  const [search, setSearch] = React.useState('');

  React.useEffect(() => {
    const timer = setTimeout(() => {
      setFilters((current) => (current.search === search ? current : { ...current, search }));
      setPagination((current) => ({ ...current, page: 0 }));
    }, 350);
    return () => clearTimeout(timer);
  }, [search]);

  const typesQuery = useQuery({
    queryKey: ['org', organization?.id, 'activity-types'],
    queryFn: () => api<string[]>('/api/v1/activity/object-types/'),
  });
  const entriesQuery = useQuery({
    queryKey: ['org', organization?.id, 'activity', pagination, filters],
    queryFn: () => api<Paginated<ActivityEntry>>(withQuery('/api/v1/activity/', { page: pagination.page + 1, page_size: pagination.pageSize, ...filters })),
    placeholderData: keepPreviousData,
  });

  const columns = React.useMemo<GridColDef<ActivityEntry>[]>(
    () => [
      { field: 'created_at', headerName: t('activity.when'), width: 170, valueFormatter: (value: string) => formatDateTime(value) },
      { field: 'actor_label', headerName: t('activity.who'), width: 200 },
      { field: 'action', headerName: t('activity.action'), width: 110, valueFormatter: (value: string) => t(`activity.actions.${value}`) },
      { field: 'object_type', headerName: t('activity.type'), width: 190 },
      { field: 'object_repr', headerName: t('activity.object'), width: 200 },
      { field: 'changes', headerName: t('activity.changes'), flex: 1, minWidth: 260, sortable: false, valueGetter: (_, row) => summary(row) },
    ],
    [t],
  );

  const setFilter = (field: 'object_type' | 'action', value: string) => {
    setFilters((current) => ({ ...current, [field]: value }));
    setPagination((current) => ({ ...current, page: 0 }));
  };

  return (
    <Stack spacing={2}>
      <Typography variant="body2" color="textSecondary">
        {t('activity.intro')}
      </Typography>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
        <TextField size="small" label={t('common.search')} value={search} placeholder={t('activity.searchHint')} onChange={(event) => setSearch(event.target.value)} sx={{ minWidth: 240 }} />
        <TextField select size="small" label={t('activity.type')} value={filters.object_type} onChange={(event) => setFilter('object_type', event.target.value)} sx={{ minWidth: 220 }}>
          <MenuItem value="">{t('common.all')}</MenuItem>
          {(typesQuery.data ?? []).map((type) => (
            <MenuItem key={type} value={type}>
              {type}
            </MenuItem>
          ))}
        </TextField>
        <TextField select size="small" label={t('activity.action')} value={filters.action} onChange={(event) => setFilter('action', event.target.value)} sx={{ minWidth: 160 }}>
          <MenuItem value="">{t('common.all')}</MenuItem>
          {ACTIONS.map((action) => (
            <MenuItem key={action} value={action}>
              {t(`activity.actions.${action}`)}
            </MenuItem>
          ))}
        </TextField>
      </Stack>
      <QueryError error={entriesQuery.error} onRetry={() => void entriesQuery.refetch()} />
      <DataGrid
        autoHeight
        rows={entriesQuery.data?.results ?? []}
        rowCount={entriesQuery.data?.count ?? 0}
        columns={columns}
        loading={entriesQuery.isFetching}
        paginationMode="server"
        paginationModel={pagination}
        onPaginationModelChange={setPagination}
        pageSizeOptions={[25, 50, 100, 200]}
        disableColumnFilter
        disableColumnSorting
        disableRowSelectionOnClick
        getRowHeight={() => 'auto'}
      />
    </Stack>
  );
}
