import * as React from 'react';
import Alert from '@mui/material/Alert';
import FormControlLabel from '@mui/material/FormControlLabel';
import Stack from '@mui/material/Stack';
import Switch from '@mui/material/Switch';
import Typography from '@mui/material/Typography';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { OrganizationSecurity } from '../../api/types';
import QueryError from '../../components/QueryError';
import useNotifications from '../../hooks/useNotifications/useNotifications';
import { useSession } from '../../session/SessionProvider';
import TwoFactorActions from '../components/TwoFactorActions';

const SECURITY_URL = '/api/v1/organizations/security/';

/** Sign-in security: this session's second factor and the organization's rule (plan U2.14). */
export default function SecurityPanel() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const { organization, can } = useSession();
  const [saving, setSaving] = React.useState(false);
  const queryKey = ['org', organization?.id, 'security'];
  const query = useQuery({ queryKey, queryFn: () => api<OrganizationSecurity>(SECURITY_URL) });
  const data = query.data;
  const manage = can('manageMembers');

  const change = async (required: boolean) => {
    setSaving(true);
    try {
      const saved = await api<OrganizationSecurity>(SECURITY_URL, { method: 'PATCH', body: { require_two_factor: required } });
      queryClient.setQueryData(queryKey, saved);
      await queryClient.invalidateQueries({ queryKey: ['session', 'organizations'] });
      notifications.show(t(required ? 'twoFactor.ruleOn' : 'twoFactor.ruleOff'), { severity: 'success', autoHideDuration: 4000 });
    } catch (error) {
      notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
    } finally {
      setSaving(false);
    }
  };

  return (
    <Stack spacing={2} sx={{ maxWidth: 720 }}>
      <QueryError error={query.error} onRetry={() => void query.refetch()} />
      {data && (
        <>
          <Typography variant="subtitle2">{t('twoFactor.yourSignIn')}</Typography>
          {data.session_two_factor ? (
            <Alert severity="success">{t('twoFactor.sessionUsed')}</Alert>
          ) : (
            <>
              <Alert severity="info">{t('twoFactor.sessionNotUsed')}</Alert>
              <TwoFactorActions />
            </>
          )}
          <Typography variant="subtitle2">{t('twoFactor.ruleTitle')}</Typography>
          <FormControlLabel
            control={
              <Switch
                checked={data.require_two_factor}
                disabled={!manage || saving || (!data.require_two_factor && !data.session_two_factor)}
                onChange={(event) => void change(event.target.checked)}
              />
            }
            label={t('twoFactor.ruleLabel')}
          />
          <Typography variant="hint">
            {!data.require_two_factor && !data.session_two_factor ? t('twoFactor.ruleNeedsSession') : t('twoFactor.ruleHint')}
          </Typography>
        </>
      )}
    </Stack>
  );
}
