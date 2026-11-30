import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import KeyIcon from '@mui/icons-material/KeyOutlined';
import PhonelinkLockIcon from '@mui/icons-material/PhonelinkLockOutlined';
import LoginIcon from '@mui/icons-material/LoginOutlined';
import { useLocation } from 'react-router';
import { useTranslation } from 'react-i18next';
import { reauthUrl, setupUrl } from '../../auth/twoFactor';

/** Set up a second factor in Keycloak, or sign in again with one already set up. */
export default function TwoFactorActions({ signInAgain = true }: { signInAgain?: boolean }) {
  const { t } = useTranslation();
  const location = useLocation();
  const next = `${location.pathname}${location.search}`;

  return (
    <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ flexWrap: 'wrap' }}>
      <Button variant="contained" startIcon={<PhonelinkLockIcon />} href={setupUrl('otp', next)}>
        {t('twoFactor.setupApp')}
      </Button>
      <Button variant="outlined" startIcon={<KeyIcon />} href={setupUrl('webauthn', next)}>
        {t('twoFactor.setupKey')}
      </Button>
      {signInAgain && (
        <Button variant="text" startIcon={<LoginIcon />} href={reauthUrl(next)}>
          {t('twoFactor.signInAgain')}
        </Button>
      )}
    </Stack>
  );
}
