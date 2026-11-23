// Layout and styles adapted from the MUI Sign-in template (MIT). Credentials are handled
// by Keycloak (OIDC); this page only starts the redirect.
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import MuiCard from '@mui/material/Card';
import Divider from '@mui/material/Divider';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { styled } from '@mui/material/styles';
import LoginRoundedIcon from '@mui/icons-material/LoginRounded';
import { useQuery } from '@tanstack/react-query';
import { Navigate, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { currentUserQuery } from '../session/SessionProvider';
import { BrandLogo } from '../brand';
import ColorModeIconDropdown from '../theme/shared/ColorModeIconDropdown';
import LanguageSwitcher from '../components/LanguageSwitcher';
import { DEMO_EMAIL, DEMO_MODE, DEMO_PASSWORD } from '../demo';

const Card = styled(MuiCard)(({ theme }) => ({
  display: 'flex',
  flexDirection: 'column',
  alignSelf: 'center',
  width: '100%',
  padding: theme.spacing(4),
  gap: theme.spacing(2),
  margin: 'auto',
  [theme.breakpoints.up('sm')]: { maxWidth: '450px' },
  boxShadow: 'hsla(220, 30%, 5%, 0.05) 0px 5px 15px 0px, hsla(220, 25%, 10%, 0.05) 0px 15px 35px -5px',
  ...theme.applyStyles('dark', {
    boxShadow: 'hsla(220, 30%, 5%, 0.5) 0px 5px 15px 0px, hsla(220, 25%, 10%, 0.08) 0px 15px 35px -5px',
  }),
}));

const SignInContainer = styled(Stack)(({ theme }) => ({
  minHeight: '100dvh',
  padding: theme.spacing(2),
  [theme.breakpoints.up('sm')]: { padding: theme.spacing(4) },
  '&::before': {
    content: '""',
    display: 'block',
    position: 'absolute',
    zIndex: -1,
    inset: 0,
    backgroundImage: 'radial-gradient(ellipse at 50% 50%, hsl(210, 100%, 97%), hsl(0, 0%, 100%))',
    backgroundRepeat: 'no-repeat',
    ...theme.applyStyles('dark', {
      backgroundImage: 'radial-gradient(at 50% 50%, hsla(210, 100%, 16%, 0.5), hsl(220, 30%, 5%))',
    }),
  },
}));

/** Only same-site paths are accepted, so a crafted link cannot redirect elsewhere. */
function safeNext(value: string | null): string {
  return value && value.startsWith('/') && !value.startsWith('//') ? value : '/';
}

export default function SignInPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const next = safeNext(params.get('next'));
  const failed = params.get('login') === 'failed';
  const userQuery = useQuery(currentUserQuery);
  if (userQuery.data) return <Navigate to={next} replace />;

  const loginUrl = (provider?: string) => {
    const query = new URLSearchParams({ next });
    if (provider) query.set('provider', provider);
    return `/api/v1/identity/auth/login/?${query.toString()}`;
  };

  return (
    <SignInContainer direction="column" sx={{ justifyContent: 'space-between' }}>
      <Box sx={{ position: 'fixed', top: '1rem', right: '1rem', display: 'flex', gap: 1 }}>
        <LanguageSwitcher />
        <ColorModeIconDropdown />
      </Box>
      <Card variant="outlined">
        <BrandLogo />
        <Typography component="h1" variant="h4" sx={{ width: '100%', fontSize: 'clamp(2rem, 10vw, 2.15rem)' }}>
          {t('auth.signIn')}
        </Typography>
        <Typography sx={{ color: 'text.secondary' }}>{t('auth.signInHint')}</Typography>
        {DEMO_MODE && (
          <Alert severity="info">
            {t('demo.credentials')} <strong>{DEMO_EMAIL}</strong> / <strong>{DEMO_PASSWORD}</strong>
          </Alert>
        )}
        {failed && (
          <Typography color="error" role="alert">
            {t('auth.signInFailed')}
          </Typography>
        )}
        <Button fullWidth variant="contained" size="large" href={loginUrl()} startIcon={<LoginRoundedIcon />}>
          {t('auth.continueWithKeycloak')}
        </Button>
        <Divider>{t('auth.or')}</Divider>
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <Button fullWidth variant="outlined" href={loginUrl('google')}>
            {t('auth.continueWith', { provider: 'Google' })}
          </Button>
          <Button fullWidth variant="outlined" href={loginUrl('microsoft')}>
            {t('auth.continueWith', { provider: 'Microsoft' })}
          </Button>
          <Typography variant="caption" sx={{ color: 'text.secondary', textAlign: 'center' }}>
            {t('auth.federationHint')}
          </Typography>
        </Box>
      </Card>
    </SignInContainer>
  );
}
