import * as React from 'react';
import Rating from '@mui/material/Rating';
import Stack from '@mui/material/Stack';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import CheckRoundedIcon from '@mui/icons-material/CheckRounded';
import BlockRoundedIcon from '@mui/icons-material/BlockRounded';
import ReplyRoundedIcon from '@mui/icons-material/ReplyRounded';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../api/client';
import type { Review, ReviewStatus } from '../../api/types';
import FormDialog from '../../components/FormDialog';
import QueryError from '../../components/QueryError';
import useNotifications from '../../hooks/useNotifications/useNotifications';
import PageContainer from '../../layout/dashboard/PageContainer';
import { useSession } from '../../session/SessionProvider';
import { formatDateTime } from '../../utils/format';

const STATUSES: ReviewStatus[] = ['pending', 'approved', 'rejected'];
interface Page {
  count: number;
  results: Review[];
}
type Editing = { kind: 'reject' | 'reply'; review: Review } | null;

/** Catalog -> Reviews: approve or reject buyers' reviews and answer them (plan U3.11). */
export default function ReviewsPage() {
  const { t } = useTranslation();
  const { organization, can } = useSession();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const [status, setStatus] = React.useState<ReviewStatus>('pending');
  const [paginationModel, setPaginationModel] = React.useState({ page: 0, pageSize: 25 });
  const [editing, setEditing] = React.useState<Editing>(null);
  const [text, setText] = React.useState('');
  const key = ['org', organization?.id, 'reviews'];
  const query = useQuery({
    queryKey: [...key, status, paginationModel.page],
    queryFn: () => api<Page>(withQuery('/api/v1/reviews/', { status, page: paginationModel.page + 1 })),
  });
  const editable = can('manageCatalog');

  const refresh = () => queryClient.invalidateQueries({ queryKey: key });
  const approve = async (review: Review) => {
    try {
      await api(`/api/v1/reviews/${review.id}/moderate/`, { method: 'POST', body: { action: 'approve' } });
      notifications.show(t('reviewsAdmin.approved'), { severity: 'success', autoHideDuration: 3000 });
      await refresh();
    } catch (error) {
      notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
    }
  };
  const open = (kind: 'reject' | 'reply', review: Review) => {
    setText(kind === 'reply' ? review.reply : '');
    setEditing({ kind, review });
  };

  const columns: GridColDef<Review>[] = [
      { field: 'created_at', headerName: t('common.created'), width: 140, valueFormatter: (value: string) => formatDateTime(value) },
      {
        field: 'product_name',
        headerName: t('orders.product'),
        width: 180,
        renderCell: ({ row }) => (
          <Stack sx={{ py: 1, whiteSpace: 'normal' }}>
            <Typography variant="body2">{row.product_name}</Typography>
            <Typography variant="hint">{row.store_name}</Typography>
          </Stack>
        ),
      },
      {
        field: 'rating',
        headerName: t('reviewsAdmin.rating'),
        width: 130,
        renderCell: ({ value }) => <Rating value={value as number} readOnly size="small" aria-label={t('reviews.stars', { count: value as number })} />,
      },
      {
        field: 'title',
        headerName: t('reviewsAdmin.review'),
        flex: 1,
        minWidth: 220,
        renderCell: ({ row }) => (
          <Stack sx={{ py: 1, whiteSpace: 'normal' }}>
            <Typography variant="subtitle2">{row.title}</Typography>
            <Typography variant="body2">{row.body}</Typography>
            {row.rejection_reason && <Typography variant="hint">{t('reviewsAdmin.reason', { reason: row.rejection_reason })}</Typography>}
            {row.reply && <Typography variant="hint">{t('reviewsAdmin.answered', { reply: row.reply })}</Typography>}
          </Stack>
        ),
      },
      { field: 'author_name', headerName: t('reviewsAdmin.author'), width: 110, valueFormatter: (value: string) => value || t('reviews.anonymous') },
      {
        field: 'actions',
        type: 'actions',
        width: 120,
        getActions: ({ row }) =>
          editable
            ? [
                ...(row.status !== 'approved'
                  ? [<GridActionsCellItem key="approve" icon={<CheckRoundedIcon />} label={t('reviewsAdmin.approve')} onClick={() => void approve(row)} />]
                  : []),
                ...(row.status !== 'rejected'
                  ? [<GridActionsCellItem key="reject" icon={<BlockRoundedIcon />} label={t('reviewsAdmin.reject')} onClick={() => open('reject', row)} />]
                  : []),
                <GridActionsCellItem key="reply" icon={<ReplyRoundedIcon />} label={t('reviewsAdmin.reply')} onClick={() => open('reply', row)} />,
              ]
            : [],
      },
  ];

  return (
    <PageContainer title={t('reviewsAdmin.title')} breadcrumbs={[{ title: t('reviewsAdmin.title') }]}>
      <Stack spacing={2}>
        <Typography variant="body2" color="textSecondary">
          {t('reviewsAdmin.intro')}
        </Typography>
        <Tabs
          value={status}
          onChange={(_, value: ReviewStatus) => {
            setStatus(value);
            setPaginationModel({ ...paginationModel, page: 0 });
          }}
        >
          {STATUSES.map((value) => (
            <Tab key={value} value={value} label={t(`reviewsAdmin.statuses.${value}`)} />
          ))}
        </Tabs>
        <QueryError error={query.error} onRetry={() => void query.refetch()} />
        <DataGrid
          autoHeight
          getRowHeight={() => 'auto'}
          rows={query.data?.results ?? []}
          rowCount={query.data?.count ?? 0}
          columns={columns}
          loading={query.isFetching}
          paginationMode="server"
          paginationModel={paginationModel}
          onPaginationModelChange={setPaginationModel}
          pageSizeOptions={[25]}
          disableRowSelectionOnClick
        />
      </Stack>
      <FormDialog
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={editing?.kind === 'reject' ? t('reviewsAdmin.reject') : t('reviewsAdmin.reply')}
        submitDisabled={editing?.kind === 'reject' && !text.trim()}
        onSubmit={async () => {
          if (!editing) return;
          if (editing.kind === 'reject') {
            await api(`/api/v1/reviews/${editing.review.id}/moderate/`, { method: 'POST', body: { action: 'reject', reason: text } });
          } else {
            await api(`/api/v1/reviews/${editing.review.id}/reply/`, { method: 'PATCH', body: { reply: text } });
          }
          await refresh();
        }}
      >
        <Typography variant="body2">{editing?.review.title}</Typography>
        <TextField
          label={editing?.kind === 'reject' ? t('reviewsAdmin.reasonLabel') : t('reviewsAdmin.replyLabel')}
          helperText={editing?.kind === 'reject' ? t('reviewsAdmin.reasonHint') : t('reviewsAdmin.replyHint')}
          required={editing?.kind === 'reject'}
          multiline={editing?.kind === 'reply'}
          minRows={editing?.kind === 'reply' ? 3 : undefined}
          autoFocus
          value={text}
          onChange={(event) => setText(event.target.value)}
          slotProps={{ htmlInput: { maxLength: editing?.kind === 'reject' ? 255 : 2000 } }}
        />
      </FormDialog>
    </PageContainer>
  );
}
