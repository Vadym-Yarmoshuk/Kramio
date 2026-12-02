import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import BlockIcon from '@mui/icons-material/Block';
import RestoreIcon from '@mui/icons-material/Restore';
import { DataGrid, GridActionsCellItem, type GridColDef } from '@mui/x-data-grid';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { Invitation, InvitationCreated, Member, OrganizationRole } from '../../api/types';
import PageContainer from '../../layout/dashboard/PageContainer';
import FormDialog from '../../components/FormDialog';
import QueryError from '../../components/QueryError';
import StatusChip from '../../components/StatusChip';
import { useSession } from '../../session/SessionProvider';
import useNotifications from '../../hooks/useNotifications/useNotifications';
import { formatDate } from '../../utils/format';
import ActivityPanel from './ActivityPanel';
import ApiKeysPanel from './ApiKeysPanel';
import PrivacyPanel from './PrivacyPanel';
import SecurityPanel from './SecurityPanel';
import NotificationSettingsPanel from './NotificationSettingsPanel';
import OrderSettingsPanel from './OrderSettingsPanel';
import WebhooksPanel from './WebhooksPanel';
import TransferHistory from './TransferHistory';

const ASSIGNABLE_ROLES: OrganizationRole[] = ['admin', 'manager', 'sales', 'warehouse', 'accountant', 'viewer'];

export default function OrganizationPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const { organization, can, selectOrganization } = useSession();
  const [tab, setTab] = React.useState(0);
  const [inviting, setInviting] = React.useState(false);
  const [invite, setInvite] = React.useState({ email: '', role: 'viewer' as OrganizationRole });
  const [lastLink, setLastLink] = React.useState('');
  const [creating, setCreating] = React.useState(false);
  const [newName, setNewName] = React.useState('');
  const manage = can('manageMembers');
  const organizationId = organization?.id;
  const base = React.useMemo(() => ['org', organizationId, 'organization'], [organizationId]);

  const membersQuery = useQuery({
    queryKey: [...base, 'members'],
    queryFn: () => api<Member[]>(`/api/v1/organizations/${organization?.id}/members/`),
    enabled: !!organization && manage,
  });
  const invitationsQuery = useQuery({
    queryKey: [...base, 'invitations'],
    queryFn: () => api<Invitation[]>(`/api/v1/organizations/${organization?.id}/invitations/`),
    enabled: !!organization && manage && tab === 1,
  });

  const updateMember = React.useCallback(
    async (member: Member, body: Partial<Pick<Member, 'role' | 'status'>>) => {
      try {
        await api(`/api/v1/organizations/${organizationId}/members/${member.id}/`, { method: 'PATCH', body });
        await queryClient.invalidateQueries({ queryKey: [...base, 'members'] });
      } catch (error) {
        notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
      }
    },
    [organizationId, queryClient, notifications, base],
  );

  const memberColumns = React.useMemo<GridColDef<Member>[]>(
    () => [
      { field: 'email', headerName: t('common.email'), flex: 1, minWidth: 220 },
      { field: 'display_name', headerName: t('common.name'), width: 180 },
      {
        field: 'role',
        headerName: t('organization.role'),
        width: 180,
        renderCell: ({ row }) =>
          row.can_manage ? (
            <TextField
              select
              size="small"
              variant="standard"
              value={row.role}
              onChange={(event) => void updateMember(row, { role: event.target.value as OrganizationRole })}
            >
              {ASSIGNABLE_ROLES.map((role) => (
                <MenuItem key={role} value={role}>
                  {t(`roles.${role}`)}
                </MenuItem>
              ))}
            </TextField>
          ) : (
            t(`roles.${row.role}`)
          ),
      },
      { field: 'status', headerName: t('common.status'), width: 130, renderCell: ({ value }) => <StatusChip kind="member" value={value} /> },
      { field: 'joined_at', headerName: t('organization.joined'), width: 130, valueFormatter: (value: string | null) => formatDate(value) },
      {
        field: 'actions',
        type: 'actions',
        width: 60,
        getActions: ({ row }) =>
          row.can_manage
            ? [
                row.status === 'active' ? (
                  <GridActionsCellItem key="suspend" icon={<BlockIcon />} label={t('organization.suspend')} onClick={() => void updateMember(row, { status: 'suspended' })} />
                ) : (
                  <GridActionsCellItem key="restore" icon={<RestoreIcon />} label={t('organization.restore')} onClick={() => void updateMember(row, { status: 'active' })} />
                ),
              ]
            : [],
      },
    ],
    [t, updateMember],
  );

  const invitationColumns = React.useMemo<GridColDef<Invitation>[]>(
    () => [
      { field: 'email', headerName: t('common.email'), flex: 1 },
      { field: 'role', headerName: t('organization.role'), width: 160, valueFormatter: (value: OrganizationRole) => t(`roles.${value}`) },
      { field: 'expires_at', headerName: t('organization.expires'), width: 160, valueFormatter: (value: string) => formatDate(value) },
    ],
    [t],
  );

  return (
    <PageContainer
      title={organization?.name ?? t('organization.title')}
      breadcrumbs={[{ title: t('organization.title') }]}
      actions={
        <Stack direction="row" spacing={1}>
          <Button variant="outlined" onClick={() => setCreating(true)}>
            {t('organization.createAnother')}
          </Button>
          {manage && (
            <Button
              variant="contained"
              startIcon={<AddIcon />}
              onClick={() => {
                setInvite({ email: '', role: 'viewer' });
                setInviting(true);
              }}
            >
              {t('organization.invite')}
            </Button>
          )}
        </Stack>
      }
    >
      <Stack spacing={2}>
        <Typography variant="hint">
          {t('organization.yourRole', { role: organization ? t(`roles.${organization.role}`) : '' })}
        </Typography>
        {!manage && <Alert severity="info">{t('organization.membersRestricted')}</Alert>}
        {!manage && <SecurityPanel />}
        {lastLink && (
          <Alert severity="success" onClose={() => setLastLink('')}>
            {t('organization.invitationSent')}
            <TextField size="small" fullWidth value={lastLink} slotProps={{ input: { readOnly: true } }} sx={{ mt: 1 }} />
          </Alert>
        )}
        {manage && (
          <>
            <Tabs value={tab} onChange={(_, value: number) => setTab(value)}>
              <Tab label={t('organization.members')} />
              <Tab label={t('organization.invitations')} />
              <Tab label={t('apiKeys.title')} />
              <Tab label={t('webhooks.title')} />
              <Tab label={t('csv.history')} />
              <Tab label={t('activity.title')} />
              <Tab label={t('privacy.title')} />
              <Tab label={t('twoFactor.tab')} />
              <Tab label={t('notifications.tab')} />
              <Tab label={t('orderSettings.tab')} />
            </Tabs>
            <QueryError error={membersQuery.error ?? invitationsQuery.error} />
            {tab === 0 && <DataGrid autoHeight rows={membersQuery.data ?? []} columns={memberColumns} loading={membersQuery.isFetching} disableRowSelectionOnClick />}
            {tab === 1 && <DataGrid autoHeight rows={invitationsQuery.data ?? []} columns={invitationColumns} loading={invitationsQuery.isFetching} disableRowSelectionOnClick />}
            {tab === 2 && <ApiKeysPanel />}
            {tab === 3 && <WebhooksPanel />}
            {tab === 4 && <TransferHistory />}
            {tab === 5 && <ActivityPanel />}
            {tab === 6 && <PrivacyPanel />}
            {tab === 7 && <SecurityPanel />}
            {tab === 8 && <NotificationSettingsPanel />}
            {tab === 9 && <OrderSettingsPanel />}
          </>
        )}
      </Stack>
      <FormDialog
        open={inviting}
        onClose={() => setInviting(false)}
        title={t('organization.invite')}
        submitLabel={t('organization.sendInvitation')}
        submitDisabled={!invite.email}
        onSubmit={async () => {
          const result = await api<InvitationCreated>(`/api/v1/organizations/${organization?.id}/invitations/`, { method: 'POST', body: invite });
          setLastLink(result.invitation_url);
          await queryClient.invalidateQueries({ queryKey: [...base, 'invitations'] });
        }}
      >
        <TextField label={t('common.email')} type="email" required autoFocus value={invite.email} onChange={(event) => setInvite({ ...invite, email: event.target.value })} />
        <TextField
          select
          label={t('organization.role')}
          value={invite.role}
          helperText={organization?.role !== 'owner' ? t('organization.adminInviteHint') : undefined}
          onChange={(event) => setInvite({ ...invite, role: event.target.value as OrganizationRole })}
        >
          {ASSIGNABLE_ROLES.map((role) => (
            <MenuItem key={role} value={role} disabled={role === 'admin' && organization?.role !== 'owner'}>
              {t(`roles.${role}`)}
            </MenuItem>
          ))}
        </TextField>
      </FormDialog>
      <FormDialog
        open={creating}
        onClose={() => setCreating(false)}
        title={t('organization.createAnother')}
        submitLabel={t('common.create')}
        submitDisabled={!newName.trim()}
        onSubmit={async () => {
          const created = await api<{ id: string }>('/api/v1/organizations/', { method: 'POST', body: { name: newName } });
          setNewName('');
          await selectOrganization(created.id);
        }}
      >
        <TextField label={t('organization.name')} required autoFocus value={newName} onChange={(event) => setNewName(event.target.value)} />
      </FormDialog>
    </PageContainer>
  );
}
