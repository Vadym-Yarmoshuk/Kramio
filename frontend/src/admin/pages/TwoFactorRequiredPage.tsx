import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { useTranslation } from 'react-i18next';
import { useSession } from '../../session/SessionProvider';
import TwoFactorActions from '../components/TwoFactorActions';

/** Shown instead of the panel when the organization requires a second factor (plan U2.14). */
export default function TwoFactorRequiredPage() {
  const { t } = useTranslation();
  const { organization, organizations } = useSession();

  return (
    <Stack sx={{ flex: 1, alignItems: 'center', justifyContent: 'center', p: 2 }}>
      <Card variant="outlined" sx={{ maxWidth: 640, width: '100%' }}>
        <CardContent>
          <Stack spacing={2}>
            <Typography variant="h5">{t('twoFactor.requiredTitle')}</Typography>
            <Typography>{t('twoFactor.requiredText', { organization: organization?.name ?? '' })}</Typography>
            <Typography variant="hint">{t('twoFactor.howTo')}</Typography>
            <TwoFactorActions />
            {organizations.length > 1 && <Typography variant="caption">{t('twoFactor.otherOrganizations')}</Typography>}
          </Stack>
        </CardContent>
      </Card>
    </Stack>
  );
}
