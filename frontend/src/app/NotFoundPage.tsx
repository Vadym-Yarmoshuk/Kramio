import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';

export default function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <Stack spacing={2} sx={{ alignItems: 'center', justifyContent: 'center', flex: 1, py: 10 }}>
      <Typography variant="h3">404</Typography>
      <Typography sx={{ color: 'text.secondary' }}>{t('errors.notFound')}</Typography>
      <Button component={Link} nativeButton={false} to="/" variant="contained">
        {t('common.backHome')}
      </Button>
    </Stack>
  );
}
