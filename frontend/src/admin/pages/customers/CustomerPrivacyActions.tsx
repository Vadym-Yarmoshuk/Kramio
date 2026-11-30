import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import DownloadIcon from '@mui/icons-material/FileDownloadOutlined';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { Customer } from '../../../api/types';
import FormDialog from '../../../components/FormDialog';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { useSession } from '../../../session/SessionProvider';
import { downloadFile } from '../../../utils/download';

/** GDPR tools for owners and admins: download the customer's data, erase it. */
export default function CustomerPrivacyActions({ customer }: { customer: Customer }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const { organization, can } = useSession();
  const [erasing, setErasing] = React.useState(false);
  const [confirmEmail, setConfirmEmail] = React.useState('');
  if (!can('manageMembers')) return null;
  const base = `/api/v1/privacy/customers/${customer.id}`;

  return (
    <>
      <Button
        variant="outlined"
        startIcon={<DownloadIcon />}
        onClick={() =>
          void downloadFile(`${base}/export/`, `customer-${customer.id}.json`).catch((error: Error) =>
            notifications.show(error.message, { severity: 'error', autoHideDuration: 6000 }),
          )
        }
      >
        {t('privacy.export')}
      </Button>
      {!customer.anonymized_at && (
        <Button
          variant="outlined"
          color="error"
          onClick={() => {
            setConfirmEmail('');
            setErasing(true);
          }}
        >
          {t('privacy.erase')}
        </Button>
      )}
      <FormDialog
        open={erasing}
        onClose={() => setErasing(false)}
        title={t('privacy.erase')}
        submitLabel={t('privacy.eraseConfirm')}
        submitDisabled={confirmEmail.trim().toLowerCase() !== customer.email.toLowerCase()}
        onSubmit={async () => {
          await api(`${base}/anonymize/`, { method: 'POST', body: { confirm_email: confirmEmail.trim() } });
          await queryClient.invalidateQueries({ queryKey: ['org', organization?.id] });
          notifications.show(t('privacy.erased'), { severity: 'success', autoHideDuration: 5000 });
        }}
      >
        <Alert severity="warning">{t('privacy.eraseWarning')}</Alert>
        <Typography variant="body2">{t('privacy.eraseTypeEmail', { email: customer.email })}</Typography>
        <TextField label={t('common.email')} value={confirmEmail} onChange={(event) => setConfirmEmail(event.target.value)} autoFocus />
      </FormDialog>
    </>
  );
}
