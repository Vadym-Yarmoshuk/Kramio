import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import FormDialog from '../components/FormDialog';
import { downloadFile } from '../utils/download';
import { storefrontBase } from './api';

/** The buyer's own data (GDPR): download it, or delete the account. */
export default function AccountPrivacy({ storeId }: { storeId: string }) {
  const { t } = useTranslation();
  const [deleting, setDeleting] = React.useState(false);
  const [error, setError] = React.useState('');

  return (
    <Stack spacing={1}>
      <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
        {t('account.privacy.title')}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
        <Button
          variant="outlined"
          onClick={() => void downloadFile(`${storefrontBase(storeId)}/account/export/`, 'my-data.json').catch((reason: Error) => setError(reason.message))}
        >
          {t('account.privacy.download')}
        </Button>
        <Button variant="outlined" color="error" onClick={() => setDeleting(true)}>
          {t('account.privacy.delete')}
        </Button>
      </Stack>
      <FormDialog
        open={deleting}
        onClose={() => setDeleting(false)}
        title={t('account.privacy.delete')}
        submitLabel={t('account.privacy.deleteConfirm')}
        onSubmit={async () => {
          const result = await api<{ delete_url: string }>(`${storefrontBase(storeId)}/account/delete/`, { method: 'POST' });
          // Keycloak asks the buyer to confirm deleting the sign-in account, then comes back.
          window.location.assign(result.delete_url);
        }}
      >
        <Typography>{t('account.privacy.deleteWarning')}</Typography>
      </FormDialog>
    </Stack>
  );
}
