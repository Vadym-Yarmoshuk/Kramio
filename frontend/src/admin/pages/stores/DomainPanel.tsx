import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import CircularProgress from '@mui/material/CircularProgress';
import Link from '@mui/material/Link';
import Stack from '@mui/material/Stack';
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableHead from '@mui/material/TableHead';
import TableRow from '@mui/material/TableRow';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { DomainState, Store, StoreDomain } from '../../../api/types';
import QueryError from '../../../components/QueryError';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { useSession } from '../../../session/SessionProvider';
import { formatDateTime } from '../../../utils/format';

const STATUS_COLOR = { pending: 'warning', verified: 'success', failed: 'error' } as const;

/** Plan U3.12: the store's own domain, the DNS records it needs and their state. */
export default function DomainPanel({ store, editable }: { store: Store; editable: boolean }) {
  const { organization } = useSession();
  const queryKey = React.useMemo(() => ['org', organization?.id, 'store-domain', store.id], [organization?.id, store.id]);
  const query = useQuery({ queryKey, queryFn: () => api<DomainState>(`/api/v1/stores/${store.id}/domain/`) });
  if (!query.data) return query.error ? <QueryError error={query.error} /> : <CircularProgress />;
  return <DomainCard store={store} editable={editable} state={query.data} queryKey={queryKey} />;
}

function DomainCard({ store, editable, state, queryKey }: { store: Store; editable: boolean; state: DomainState; queryKey: unknown[] }) {
  const { t } = useTranslation();
  const { organization } = useSession();
  const notifications = useNotifications();
  const dialogs = useDialogs();
  const queryClient = useQueryClient();
  const [hostname, setHostname] = React.useState('');
  const [error, setError] = React.useState('');
  const url = `/api/v1/stores/${store.id}/domain/`;
  const done = (saved: DomainState) => {
    queryClient.setQueryData(queryKey, saved);
    // The storefront address of the store changes with an active domain.
    void queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'stores'] });
  };
  const failed = (reason: Error) => notifications.show(reason.message, { severity: 'error', autoHideDuration: 6000 });
  const connect = useMutation({
    mutationFn: () => api<DomainState>(url, { method: 'PUT', body: { hostname } }),
    onSuccess: (saved) => {
      setHostname('');
      setError('');
      done(saved);
    },
    onError: (reason: Error) => setError(reason.message),
  });
  const check = useMutation({
    mutationFn: () => api<DomainState>(`${url}check/`, { method: 'POST' }),
    onSuccess: done,
    onError: failed,
  });
  const remove = useMutation({
    mutationFn: () => api<DomainState>(url, { method: 'DELETE' }),
    onSuccess: done,
    onError: failed,
  });
  const domain = state.domain;

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack spacing={2} sx={{ maxWidth: 820 }}>
          <Typography variant="hint">{t('domains.hint')}</Typography>
          {domain ? (
            <DomainDetails domain={domain} state={state} />
          ) : (
            editable && (
              <Stack
                component="form"
                direction={{ xs: 'column', sm: 'row' }}
                spacing={2}
                sx={{ alignItems: { sm: 'flex-start' } }}
                onSubmit={(event: React.FormEvent) => {
                  event.preventDefault();
                  connect.mutate();
                }}
              >
                <TextField
                  label={t('domains.hostname')}
                  placeholder="shop.example.com"
                  value={hostname}
                  onChange={(event) => setHostname(event.target.value)}
                  error={!!error}
                  helperText={error || t('domains.hostnameHint')}
                  required
                  sx={{ flex: 1 }}
                />
                <Button type="submit" variant="contained" disabled={connect.isPending}>
                  {t('domains.connect')}
                </Button>
              </Stack>
            )
          )}
          {domain && editable && (
            <Stack direction="row" spacing={1}>
              <Button variant="contained" onClick={() => check.mutate()} disabled={check.isPending}>
                {t('domains.checkNow')}
              </Button>
              <Button
                color="error"
                onClick={() => {
                  void dialogs
                    .confirm(t('domains.removeConfirm', { hostname: domain.hostname }), { severity: 'error', okText: t('domains.remove') })
                    .then((confirmed) => {
                      if (confirmed) remove.mutate();
                    });
                }}
                disabled={remove.isPending}
              >
                {t('domains.remove')}
              </Button>
            </Stack>
          )}
        </Stack>
      </CardContent>
    </Card>
  );
}

function DomainDetails({ domain, state }: { domain: StoreDomain; state: DomainState }) {
  const { t } = useTranslation();
  const records = [
    { type: 'TXT', name: domain.txt_name, value: domain.txt_value },
    { type: 'CNAME', name: domain.hostname, value: state.target },
  ];
  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
        <Typography variant="h6" component="p">
          {domain.hostname}
        </Typography>
        <Chip size="small" color={STATUS_COLOR[domain.status]} label={t(`domains.status.${domain.status}`)} />
      </Stack>
      {domain.url ? (
        <Alert severity="success">
          {t('domains.active')}{' '}
          <Link href={domain.url} target="_blank" rel="noreferrer">
            {domain.url}
          </Link>
        </Alert>
      ) : (
        domain.problem && <Alert severity={domain.status === 'failed' ? 'error' : 'warning'}>{t(`domains.problem.${domain.problem}`)}</Alert>
      )}
      {domain.status !== 'verified' && (
        <>
          <Typography>{t('domains.records')}</Typography>
          <Table size="small" aria-label={t('domains.records')}>
            <TableHead>
              <TableRow>
                <TableCell>{t('domains.recordType')}</TableCell>
                <TableCell>{t('domains.recordName')}</TableCell>
                <TableCell>{t('domains.recordValue')}</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {records.map((record) => (
                <TableRow key={record.type}>
                  <TableCell>{record.type}</TableCell>
                  <TableCell sx={{ wordBreak: 'break-all' }}>{record.name}</TableCell>
                  <TableCell sx={{ wordBreak: 'break-all' }}>{record.value}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <Typography variant="hint">
            {state.addresses.length > 0 ? t('domains.apexWithAddresses', { addresses: state.addresses.join(', ') }) : t('domains.apex')}
          </Typography>
          <Typography variant="hint">{t('domains.waiting')}</Typography>
        </>
      )}
      {domain.last_checked_at && (
        <Typography variant="caption">{t('domains.lastChecked', { time: formatDateTime(domain.last_checked_at) })}</Typography>
      )}
    </Stack>
  );
}
