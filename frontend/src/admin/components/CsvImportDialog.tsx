import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import Stack from '@mui/material/Stack';
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableHead from '@mui/material/TableHead';
import TableRow from '@mui/material/TableRow';
import Typography from '@mui/material/Typography';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { ImportReport } from '../../api/types';
import useNotifications from '../../hooks/useNotifications/useNotifications';

/**
 * Two steps: "Check file" sends the file with dry_run (nothing is saved) and shows the
 * totals and the errors per row; "Import" sends it again and saves all rows or none.
 */
export default function CsvImportDialog({
  open,
  onClose,
  title,
  help,
  url,
  fields = {},
  onImported,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  help: string;
  url: string;
  /** Extra form fields, such as store_id or reason. */
  fields?: Record<string, string>;
  onImported: () => void;
  children?: React.ReactNode;
}) {
  const { t } = useTranslation();
  const notifications = useNotifications();
  const [file, setFile] = React.useState<File | null>(null);
  const [report, setReport] = React.useState<ImportReport | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState('');

  // Start empty next time: the state is cleared when the dialog closes.
  const close = () => {
    setFile(null);
    setReport(null);
    setError('');
    onClose();
  };

  const send = async (dryRun: boolean) => {
    if (!file) return;
    const body = new FormData();
    body.append('file', file);
    body.append('dry_run', String(dryRun));
    Object.entries(fields).forEach(([key, value]) => body.append(key, value));
    setBusy(true);
    setError('');
    try {
      const result = await api<ImportReport>(url, { method: 'POST', body });
      setReport(result);
      if (result.applied) {
        notifications.show(t('csv.imported', { count: result.rows }), { severity: 'success', autoHideDuration: 4000 });
        onImported();
        close();
      }
    } catch (sendError) {
      setReport(null);
      setError((sendError as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const ready = !!report && report.error_count === 0 && report.rows > 0;

  return (
    <Dialog open={open} onClose={busy ? undefined : close} fullWidth maxWidth="md">
      <DialogTitle>{title}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <Typography variant="body2" color="textSecondary">
            {help}
          </Typography>
          {children}
          <Stack direction="row" spacing={2} sx={{ alignItems: 'center' }}>
            <Button component="label" variant="outlined" startIcon={<UploadFileIcon />} disabled={busy}>
              {t('csv.chooseFile')}
              <input
                hidden
                type="file"
                accept=".csv,text/csv"
                onChange={(event) => {
                  setFile(event.target.files?.[0] ?? null);
                  setReport(null);
                  event.target.value = '';
                }}
              />
            </Button>
            <Typography variant="body2">{file?.name ?? t('csv.noFile')}</Typography>
          </Stack>
          {error && <Alert severity="error">{error}</Alert>}
          {report && (
            <Alert severity={report.error_count ? 'error' : 'success'}>
              <Typography variant="body2">
                {t('csv.rows', { count: report.rows })}
                {Object.entries(report.totals).map(([key, value]) => ` · ${t(`csv.totals.${key}`, { defaultValue: key })}: ${value}`)}
              </Typography>
              <Typography variant="body2">
                {report.error_count ? t('csv.errorsFound', { count: report.error_count }) : t('csv.noErrors')}
              </Typography>
            </Alert>
          )}
          {report && report.errors.length > 0 && (
            <Table size="small" aria-label={t('csv.errorsTable')}>
              <TableHead>
                <TableRow>
                  <TableCell>{t('csv.row')}</TableCell>
                  <TableCell>{t('csv.column')}</TableCell>
                  <TableCell>{t('csv.problem')}</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {report.errors.map((item, index) => (
                  <TableRow key={index}>
                    <TableCell>{item.row}</TableCell>
                    <TableCell>{item.column}</TableCell>
                    <TableCell>{item.message}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          {report && report.error_count > report.errors.length && (
            <Typography variant="hint">{t('csv.moreErrors', { shown: report.errors.length })}</Typography>
          )}
        </Stack>
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button onClick={close} disabled={busy}>
          {t('common.cancel')}
        </Button>
        <Button onClick={() => void send(true)} disabled={!file || busy}>
          {t('csv.check')}
        </Button>
        <Button variant="contained" onClick={() => void send(false)} disabled={!ready || busy}>
          {t('csv.apply')}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
