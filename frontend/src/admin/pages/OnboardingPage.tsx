import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';

/** Shown when the signed-in user has no organization yet. */
export default function OnboardingPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [name, setName] = React.useState('');
  const [error, setError] = React.useState('');
  const [busy, setBusy] = React.useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api('/api/v1/organizations/', { method: 'POST', body: { name } });
      await queryClient.invalidateQueries({ queryKey: ['session'] });
    } catch (submitError) {
      setError((submitError as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack sx={{ flex: 1, alignItems: 'center', justifyContent: 'center', p: 2 }}>
      <Card variant="outlined" sx={{ maxWidth: 480, width: '100%' }}>
        <CardContent>
          <Stack component="form" spacing={2} onSubmit={(event) => void submit(event)}>
            <Typography variant="h5">{t('onboarding.title')}</Typography>
            <Typography sx={{ color: 'text.secondary' }}>{t('onboarding.description')}</Typography>
            {error && <Alert severity="error">{error}</Alert>}
            <TextField
              label={t('organization.name')}
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
              autoFocus
            />
            <Button type="submit" variant="contained" disabled={busy || !name.trim()}>
              {t('onboarding.create')}
            </Button>
            <Typography variant="caption" sx={{ color: 'text.secondary' }}>
              {t('onboarding.invitedHint')}
            </Typography>
          </Stack>
        </CardContent>
      </Card>
    </Stack>
  );
}
