import * as React from 'react';
import { DataGrid, type GridColDef } from '@mui/x-data-grid';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { Transfer } from '../../api/types';
import QueryError from '../../components/QueryError';
import { useSession } from '../../session/SessionProvider';
import { formatDateTime } from '../../utils/format';

/** The last 100 CSV imports and exports: who took which data (owners and admins). */
export default function TransferHistory() {
  const { t } = useTranslation();
  const { organization } = useSession();
  const query = useQuery({
    queryKey: ['org', organization?.id, 'transfers'],
    queryFn: () => api<Transfer[]>('/api/v1/exchange/history/'),
  });
  const columns = React.useMemo<GridColDef<Transfer>[]>(
    () => [
      { field: 'created_at', headerName: t('csv.when'), width: 170, valueFormatter: (value: string) => formatDateTime(value) },
      { field: 'direction', headerName: t('csv.operation'), width: 120, valueFormatter: (value: string) => t(`csv.directions.${value}`) },
      { field: 'kind', headerName: t('csv.data'), width: 130, valueFormatter: (value: string) => t(`csv.kinds.${value}`) },
      { field: 'store', headerName: t('csv.store'), width: 160 },
      { field: 'user', headerName: t('inventory.by'), width: 200 },
      { field: 'rows', headerName: t('csv.rowCount'), type: 'number', width: 100 },
      {
        field: 'details',
        headerName: t('csv.details'),
        flex: 1,
        minWidth: 200,
        sortable: false,
        valueGetter: (_, row) =>
          [row.filename, ...Object.entries(row.details).map(([key, value]) => `${key}: ${String(value)}`)].filter(Boolean).join(' · '),
      },
    ],
    [t],
  );
  return (
    <>
      <QueryError error={query.error} onRetry={() => void query.refetch()} />
      <DataGrid autoHeight rows={query.data ?? []} columns={columns} loading={query.isFetching} disableRowSelectionOnClick />
    </>
  );
}
