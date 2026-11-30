import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Checkbox from '@mui/material/Checkbox';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import FormControlLabel from '@mui/material/FormControlLabel';
import FormGroup from '@mui/material/FormGroup';
import FormLabel from '@mui/material/FormLabel';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import DeleteIcon from '@mui/icons-material/DeleteOutlined';
import HistoryIcon from '@mui/icons-material/History';
import KeyIcon from '@mui/icons-material/Key';
import PauseIcon from '@mui/icons-material/PauseCircleOutlined';
import PlayIcon from '@mui/icons-material/PlayCircleOutlined';
import ReplayIcon from '@mui/icons-material/Replay';
import SendIcon from '@mui/icons-material/Send';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { WebhookDelivery, WebhookEndpoint, WebhookEndpointWithSecret, WebhookEvent } from '../../api/types';
import FormDialog from '../../components/FormDialog';
import QueryError from '../../components/QueryError';
import useNotifications from '../../hooks/useNotifications/useNotifications';
import { useSession } from '../../session/SessionProvider';
import { formatDateTime } from '../../utils/format';

const BASE = '/api/v1/integrations';

function endpointState(endpoint: WebhookEndpoint) {
  if (!endpoint.is_active) return 'off';
  return endpoint.failing_since ? 'failing' : 'active';
}

/** The deliveries of one endpoint, with their attempts; failed ones can be sent again. */
function DeliveriesDialog({ endpoint, onClose }: { endpoint: WebhookEndpoint | null; onClose: () => void }) {
  const { t } = useTranslation();
  const notifications = useNotifications();
  const query = useQuery({
    queryKey: ['webhook-deliveries', endpoint?.id],
    queryFn: () => api<WebhookDelivery[]>(`${BASE}/webhooks/${endpoint?.id}/deliveries/`),
    enabled: !!endpoint,
    refetchInterval: 5000,
  });
  const columns = React.useMemo<GridColDef<WebhookDelivery>[]>(
    () => [
      { field: 'created_at', headerName: t('webhooks.when'), width: 170, valueFormatter: (value: string) => formatDateTime(value) },
      { field: 'event_type', headerName: t('webhooks.event'), width: 190 },
      { field: 'status', headerName: t('common.status'), width: 120, valueFormatter: (value: string) => t(`webhooks.deliveryStatus.${value}`) },
      { field: 'attempts', headerName: t('webhooks.attempts'), type: 'number', width: 90 },
      { field: 'response_status', headerName: t('webhooks.response'), width: 100 },
      { field: 'last_error', headerName: t('webhooks.error'), flex: 1, minWidth: 160 },
      {
        field: 'actions',
        type: 'actions',
        width: 60,
        getActions: ({ row }) =>
          row.status === 'failed'
            ? [
                <GridActionsCellItem
                  key="retry"
                  icon={<ReplayIcon />}
                  label={t('webhooks.resend')}
                  onClick={() =>
                    void api(`${BASE}/webhook-deliveries/${row.id}/retry/`, { method: 'POST' })
                      .then(() => query.refetch())
                      .catch((error: Error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 6000 }))
                  }
                />,
              ]
            : [],
      },
    ],
    [t, query, notifications],
  );
  return (
    <Dialog open={!!endpoint} onClose={onClose} fullWidth maxWidth="lg">
      <DialogTitle>{t('webhooks.deliveriesOf', { url: endpoint?.url ?? '' })}</DialogTitle>
      <DialogContent>
        <QueryError error={query.error} />
        <DataGrid autoHeight rows={query.data ?? []} columns={columns} loading={query.isLoading} disableRowSelectionOnClick />
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button onClick={onClose}>{t('common.close')}</Button>
      </DialogActions>
    </Dialog>
  );
}

/** Outgoing webhooks: endpoints, the events they get, the signing secret, deliveries. */
export default function WebhooksPanel() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const { organization } = useSession();
  const queryKey = React.useMemo(() => ['org', organization?.id, 'webhooks'], [organization?.id]);
  const endpointsQuery = useQuery({ queryKey, queryFn: () => api<WebhookEndpoint[]>(`${BASE}/webhooks/`) });
  const eventsQuery = useQuery({ queryKey: ['webhook-events'], queryFn: () => api<WebhookEvent[]>(`${BASE}/webhook-events/`), staleTime: Infinity });
  const [creating, setCreating] = React.useState(false);
  const [form, setForm] = React.useState({ url: '', description: '', events: [] as string[] });
  const [secret, setSecret] = React.useState<WebhookEndpointWithSecret | null>(null);
  const [deliveriesOf, setDeliveriesOf] = React.useState<WebhookEndpoint | null>(null);
  const [deleting, setDeleting] = React.useState<WebhookEndpoint | null>(null);

  const act = React.useCallback(
    async (path: string, method: 'POST' | 'PATCH', body?: unknown, done?: string) => {
      try {
        const result = await api<unknown>(path, { method, body });
        await queryClient.invalidateQueries({ queryKey });
        if (done) notifications.show(done, { severity: 'success', autoHideDuration: 3000 });
        return result;
      } catch (error) {
        notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
        return null;
      }
    },
    [queryClient, notifications, queryKey],
  );

  const columns = React.useMemo<GridColDef<WebhookEndpoint>[]>(
    () => [
      { field: 'url', headerName: t('webhooks.url'), flex: 1, minWidth: 220 },
      { field: 'events', headerName: t('webhooks.events'), width: 220, valueGetter: (_, row) => row.events.join(', ') },
      { field: 'state', headerName: t('common.status'), width: 130, valueGetter: (_, row) => t(`webhooks.state.${endpointState(row)}`) },
      { field: 'last_success_at', headerName: t('webhooks.lastSuccess'), width: 170, valueFormatter: (value: string | null) => (value ? formatDateTime(value) : '—') },
      {
        field: 'actions',
        type: 'actions',
        width: 80,
        getActions: ({ row }) => [
          <GridActionsCellItem key="deliveries" icon={<HistoryIcon />} label={t('webhooks.deliveries')} onClick={() => setDeliveriesOf(row)} showInMenu />,
          <GridActionsCellItem
            key="test"
            icon={<SendIcon />}
            label={t('webhooks.sendTest')}
            disabled={!row.is_active}
            onClick={() => void act(`${BASE}/webhooks/${row.id}/test/`, 'POST', undefined, t('webhooks.testSent'))}
            showInMenu
          />,
          <GridActionsCellItem
            key="toggle"
            icon={row.is_active ? <PauseIcon /> : <PlayIcon />}
            label={row.is_active ? t('webhooks.switchOff') : t('webhooks.switchOn')}
            onClick={() => void act(`${BASE}/webhooks/${row.id}/`, 'PATCH', { is_active: !row.is_active })}
            showInMenu
          />,
          <GridActionsCellItem
            key="rotate"
            icon={<KeyIcon />}
            label={t('webhooks.rotate')}
            onClick={() => void act(`${BASE}/webhooks/${row.id}/rotate-secret/`, 'POST').then((result) => result && setSecret(result as WebhookEndpointWithSecret))}
            showInMenu
          />,
          <GridActionsCellItem key="delete" icon={<DeleteIcon />} label={t('common.delete')} onClick={() => setDeleting(row)} showInMenu />,
        ],
      },
    ],
    [t, act],
  );

  const toggleEvent = (type: string) =>
    setForm((current) => ({ ...current, events: current.events.includes(type) ? current.events.filter((item) => item !== type) : [...current.events, type] }));

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ alignItems: { sm: 'center' }, justifyContent: 'space-between' }}>
        <Typography variant="body2" color="textSecondary">
          {t('webhooks.intro')}
        </Typography>
        <Button
          variant="contained"
          startIcon={<AddIcon />}
          onClick={() => {
            setForm({ url: '', description: '', events: [] });
            setCreating(true);
          }}
          sx={{ flexShrink: 0 }}
        >
          {t('webhooks.create')}
        </Button>
      </Stack>
      {secret && (
        <Alert severity="warning" onClose={() => setSecret(null)}>
          {t('webhooks.copySecret', { url: secret.url })}
          <TextField size="small" fullWidth value={secret.secret} sx={{ mt: 1 }} slotProps={{ htmlInput: { readOnly: true, 'aria-label': t('webhooks.secret') } }} />
        </Alert>
      )}
      <QueryError error={endpointsQuery.error} onRetry={() => void endpointsQuery.refetch()} />
      <DataGrid autoHeight rows={endpointsQuery.data ?? []} columns={columns} loading={endpointsQuery.isFetching} disableRowSelectionOnClick />
      <FormDialog
        open={creating}
        onClose={() => setCreating(false)}
        title={t('webhooks.create')}
        submitLabel={t('common.create')}
        submitDisabled={!form.url.trim() || form.events.length === 0}
        onSubmit={async () => {
          const created = await api<WebhookEndpointWithSecret>(`${BASE}/webhooks/`, { method: 'POST', body: form });
          setSecret(created);
          await queryClient.invalidateQueries({ queryKey });
        }}
      >
        <TextField label={t('webhooks.url')} type="url" required autoFocus value={form.url} helperText={t('webhooks.urlHint')} onChange={(event) => setForm({ ...form, url: event.target.value })} />
        <TextField label={t('webhooks.description')} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
        <FormLabel component="legend">{t('webhooks.events')}</FormLabel>
        <FormGroup>
          {(eventsQuery.data ?? []).map((event) => (
            <FormControlLabel
              key={event.type}
              control={<Checkbox checked={form.events.includes(event.type)} onChange={() => toggleEvent(event.type)} />}
              label={
                <span>
                  <Typography component="span" variant="body2">
                    {event.type}
                  </Typography>{' '}
                  <Typography component="span" variant="hint">
                    {event.description}
                  </Typography>
                </span>
              }
            />
          ))}
        </FormGroup>
      </FormDialog>
      <FormDialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title={t('webhooks.delete')}
        submitLabel={t('common.delete')}
        onSubmit={async () => {
          await api(`${BASE}/webhooks/${deleting?.id}/`, { method: 'DELETE' });
          await queryClient.invalidateQueries({ queryKey });
        }}
      >
        <Typography>{t('webhooks.deleteConfirm', { url: deleting?.url ?? '' })}</Typography>
      </FormDialog>
      <DeliveriesDialog endpoint={deliveriesOf} onClose={() => setDeliveriesOf(null)} />
    </Stack>
  );
}
