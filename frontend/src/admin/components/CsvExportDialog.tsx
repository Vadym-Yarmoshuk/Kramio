import * as React from 'react';
import Alert from '@mui/material/Alert';
import MenuItem from '@mui/material/MenuItem';
import TextField from '@mui/material/TextField';
import { useTranslation } from 'react-i18next';
import { withQuery } from '../../api/client';
import FormDialog from '../../components/FormDialog';
import { downloadFile } from '../../utils/download';

type Delimiter = 'comma' | 'semicolon';

/** Excel in Polish settings opens semicolon files directly; English Excel opens commas. */
export const defaultDelimiter = (language: string): Delimiter => (language.startsWith('pl') ? 'semicolon' : 'comma');

/**
 * Downloads a CSV export. The user picks the separator; `children` adds filters (dates)
 * and `warning` tells that the file holds personal data.
 */
export default function CsvExportDialog({
  open,
  onClose,
  title,
  url,
  params,
  filename,
  warning,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  url: string;
  params: Record<string, string | undefined>;
  filename: string;
  warning?: string;
  children?: React.ReactNode;
}) {
  const { t, i18n } = useTranslation();
  const [delimiter, setDelimiter] = React.useState<Delimiter>(() => defaultDelimiter(i18n.language));

  return (
    <FormDialog
      open={open}
      onClose={onClose}
      title={title}
      submitLabel={t('csv.download')}
      maxWidth="xs"
      onSubmit={() => downloadFile(withQuery(url, { ...params, delimiter }), filename)}
    >
      {warning && <Alert severity="warning">{warning}</Alert>}
      {children}
      <TextField select label={t('csv.delimiter')} value={delimiter} onChange={(event) => setDelimiter(event.target.value as Delimiter)}>
        <MenuItem value="semicolon">{t('csv.semicolon')}</MenuItem>
        <MenuItem value="comma">{t('csv.comma')}</MenuItem>
      </TextField>
    </FormDialog>
  );
}
