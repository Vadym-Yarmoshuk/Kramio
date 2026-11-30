import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import IconButton from '@mui/material/IconButton';
import InputAdornment from '@mui/material/InputAdornment';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import BlockIcon from '@mui/icons-material/Block';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { ApiKey, ApiKeyCreated, ApiKeyRole } from '../../api/types';
import FormDialog from '../../components/FormDialog';
import QueryError from '../../components/QueryError';
import useNotifications from '../../hooks/useNotifications/useNotifications';
import { useSession } from '../../session/SessionProvider';
import { formatDate, formatDateTime } from '../../utils/format';

const KEY_ROLES: ApiKeyRole[] = ['manager', 'sales', 'warehouse', 'accountant', 'viewer'];
const EMPTY_FORM = { name: '', role: 'viewer' as ApiKeyRole, expires: '' };

/** Organization API keys for integrations: create (the key is shown once), list, revoke. */
export default function ApiKeysPanel() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const { organization } = useSession();
  const queryKey = ['org', organization?.id, 'api-keys'];
  const keysQuery = useQuery({ queryKey, queryFn: () => api<ApiKey[]>('/api/v1/integrations/api-keys/') });
  const [creating, setCreating] = React.useState(false);
  const [form, setForm] = React.useState(EMPTY_FORM);
  const [created, setCreated] = React.useState<ApiKeyCreated | null>(null);
  const [revoking, setRevoking] = React.useState<ApiKey | null>(null);

  const columns = React.useMemo<GridColDef<ApiKey>[]>(
    () => [
      { field: 'name', headerName: t('common.name'), flex: 1, minWidth: 160 },
      { field: 'prefix', headerName: t('apiKeys.key'), width: 190, valueFormatter: (value: string) => `kramio_${value}_…` },
      { field: 'role', headerName: t('organization.role'), width: 130, valueFormatter: (value: string) => t(`roles.${value}`) },
      { field: 'status', headerName: t('common.status'), width: 120, valueFormatter: (value: string) => t(`apiKeys.status.${value}`) },
      { field: 'last_used_at', headerName: t('apiKeys.lastUsed'), width: 170, valueFormatter: (value: string | null) => (value ? formatDateTime(value) : '—') },
      { field: 'expires_at', headerName: t('apiKeys.expires'), width: 130, valueFormatter: (value: string | null) => (value ? formatDate(value) : t('apiKeys.never')) },
      { field: 'created_by', headerName: t('apiKeys.createdBy'), width: 200 },
      {
        field: 'actions',
        type: 'actions',
        width: 60,
        getActions: ({ row }) =>
          row.status === 'revoked'
            ? []
            : [<GridActionsCellItem key="revoke" icon={<BlockIcon />} label={t('apiKeys.revoke')} onClick={() => setRevoking(row)} />],
      },
    ],
    [t],
  );

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ alignItems: { sm: 'center' }, justifyContent: 'space-between' }}>
        <Typography variant="body2" color="textSecondary">
          {t('apiKeys.intro')}
        </Typography>
        <Button
          variant="contained"
          startIcon={<AddIcon />}
          onClick={() => {
            setForm(EMPTY_FORM);
            setCreating(true);
          }}
          sx={{ flexShrink: 0 }}
        >
          {t('apiKeys.create')}
        </Button>
      </Stack>
      {created && (
        <Alert severity="warning" onClose={() => setCreated(null)}>
          {t('apiKeys.copyNow', { name: created.name })}
          <TextField
            size="small"
            fullWidth
            value={created.token}
            sx={{ mt: 1 }}
            slotProps={{
              htmlInput: { 'aria-label': t('apiKeys.key') },
              input: {
                readOnly: true,
                endAdornment: (
                  <InputAdornment position="end">
                    <IconButton
                      aria-label={t('apiKeys.copy')}
                      onClick={() =>
                        void navigator.clipboard.writeText(created.token).then(() => notifications.show(t('apiKeys.copied'), { severity: 'success', autoHideDuration: 3000 }))
                      }
                    >
                      <ContentCopyIcon fontSize="small" />
                    </IconButton>
                  </InputAdornment>
                ),
              },
            }}
          />
        </Alert>
      )}
      <QueryError error={keysQuery.error} onRetry={() => void keysQuery.refetch()} />
      <DataGrid autoHeight rows={keysQuery.data ?? []} columns={columns} loading={keysQuery.isFetching} disableRowSelectionOnClick />
      <FormDialog
        open={creating}
        onClose={() => setCreating(false)}
        title={t('apiKeys.create')}
        submitLabel={t('common.create')}
        submitDisabled={!form.name.trim()}
        onSubmit={async () => {
          const result = await api<ApiKeyCreated>('/api/v1/integrations/api-keys/', {
            method: 'POST',
            // The key works until the end of the chosen day (local time).
            body: { name: form.name, role: form.role, expires_at: form.expires ? new Date(`${form.expires}T23:59:59`).toISOString() : null },
          });
          setCreated(result);
          await queryClient.invalidateQueries({ queryKey });
        }}
      >
        <TextField label={t('common.name')} required autoFocus value={form.name} helperText={t('apiKeys.nameHint')} onChange={(event) => setForm({ ...form, name: event.target.value })} />
        <TextField select label={t('organization.role')} value={form.role} helperText={t('apiKeys.roleHint')} onChange={(event) => setForm({ ...form, role: event.target.value as ApiKeyRole })}>
          {KEY_ROLES.map((role) => (
            <MenuItem key={role} value={role}>
              {t(`roles.${role}`)}
            </MenuItem>
          ))}
        </TextField>
        <TextField
          type="date"
          label={t('apiKeys.expires')}
          value={form.expires}
          helperText={t('apiKeys.expiresHint')}
          onChange={(event) => setForm({ ...form, expires: event.target.value })}
          slotProps={{ inputLabel: { shrink: true } }}
        />
      </FormDialog>
      <FormDialog
        open={revoking !== null}
        onClose={() => setRevoking(null)}
        title={t('apiKeys.revoke')}
        submitLabel={t('apiKeys.revoke')}
        onSubmit={async () => {
          await api(`/api/v1/integrations/api-keys/${revoking?.id}/`, { method: 'DELETE' });
          await queryClient.invalidateQueries({ queryKey });
        }}
      >
        <Typography>{t('apiKeys.revokeConfirm', { name: revoking?.name ?? '' })}</Typography>
      </FormDialog>
    </Stack>
  );
}
