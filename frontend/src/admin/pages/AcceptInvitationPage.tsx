import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import Stack from '@mui/material/Stack';
import { useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import PageContainer from '../../layout/dashboard/PageContainer';

/** Accepts `/invite#invite=<token>` links sent by email. The token never reaches server logs. */
export default function AcceptInvitationPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const token = React.useMemo(() => new URLSearchParams(window.location.hash.slice(1)).get('invite') ?? '', []);
  const [state, setState] = React.useState<{ status: 'working' | 'done' | 'error'; message: string }>({
    status: token ? 'working' : 'error',
    message: token ? '' : t('invitation.missingToken'),
  });
  const started = React.useRef(false);

  React.useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    api<{ organization_name: string }>('/api/v1/organizations/invitations/accept/', {
      method: 'POST',
      body: { token },
    })
      .then(async (result) => {
        window.history.replaceState(null, '', '/invite');
        await queryClient.invalidateQueries({ queryKey: ['session'] });
        setState({ status: 'done', message: t('invitation.accepted', { organization: result.organization_name }) });
      })
      .catch((error: Error) => setState({ status: 'error', message: error.message }));
  }, [token, queryClient, t]);

  return (
    <PageContainer title={t('invitation.title')}>
      <Stack spacing={2} sx={{ maxWidth: 560 }}>
        {state.status === 'working' && <CircularProgress />}
        {state.status === 'done' && <Alert severity="success">{state.message}</Alert>}
        {state.status === 'error' && <Alert severity="error">{state.message}</Alert>}
        {state.status !== 'working' && (
          <Button variant="contained" sx={{ alignSelf: 'start' }} onClick={() => void navigate('/')}>
            {t('common.continue')}
          </Button>
        )}
      </Stack>
    </PageContainer>
  );
}
