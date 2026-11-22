import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import IconButton from '@mui/material/IconButton';
import Stack from '@mui/material/Stack';
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableHead from '@mui/material/TableHead';
import TableRow from '@mui/material/TableRow';
import TextField from '@mui/material/TextField';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import CloudUploadOutlinedIcon from '@mui/icons-material/CloudUploadOutlined';
import DeleteOutlineOutlinedIcon from '@mui/icons-material/DeleteOutlineOutlined';
import DownloadOutlinedIcon from '@mui/icons-material/DownloadOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import UploadFileOutlinedIcon from '@mui/icons-material/UploadFileOutlined';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { DigitalAsset, Product } from '../../../api/types';
import FormDialog from '../../../components/FormDialog';
import QueryError from '../../../components/QueryError';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { useSession } from '../../../session/SessionProvider';
import { formatBytes, formatDateTime } from '../../../utils/format';

interface PolicyForm {
  name: string;
  download_limit: string;
  access_days: string;
}

const toNumberOrNull = (value: string) => (value.trim() === '' ? null : Number(value));

/** Files that buyers of a digital product receive after payment. */
export default function DigitalFilesPanel({ product }: { product: Product }) {
  const { t } = useTranslation();
  const { organization, can } = useSession();
  const dialogs = useDialogs();
  const notifications = useNotifications();
  const queryClient = useQueryClient();
  const queryKey = ['org', organization?.id, 'digital-assets', product.id];
  const assetsQuery = useQuery({
    queryKey,
    queryFn: () => api<DigitalAsset[]>(`/api/v1/products/${product.id}/digital-assets/`),
  });
  const editable = can('manageCatalog');
  const [busy, setBusy] = React.useState(false);
  const [editing, setEditing] = React.useState<DigitalAsset | null>(null);
  const [form, setForm] = React.useState<PolicyForm>({ name: '', download_limit: '', access_days: '' });
  const refresh = () => queryClient.invalidateQueries({ queryKey });
  const fail = (error: unknown) => notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });

  const run = async (action: () => Promise<unknown>, success?: string) => {
    setBusy(true);
    try {
      await action();
      await refresh();
      if (success) notifications.show(success, { severity: 'success', autoHideDuration: 3000 });
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  const upload = (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    const body = new FormData();
    body.append('file', file);
    void run(() => api(`/api/v1/products/${product.id}/digital-assets/`, { method: 'POST', body }), t('digitalFiles.uploaded'));
  };

  const replace = (asset: DigitalAsset, files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    const body = new FormData();
    body.append('file', file);
    void run(() => api(`/api/v1/products/digital-assets/${asset.id}/file/`, { method: 'POST', body }), t('digitalFiles.replaced'));
  };

  const remove = async (asset: DigitalAsset) => {
    const message = asset.delivery_count > 0 ? t('digitalFiles.archiveConfirm') : t('digitalFiles.deleteConfirm');
    const confirmed = await dialogs.confirm(message, { severity: 'error', okText: t('common.delete') });
    if (!confirmed) return;
    await run(() => api(`/api/v1/products/digital-assets/${asset.id}/`, { method: 'DELETE' }));
  };

  const download = (asset: DigitalAsset) => {
    window.location.assign(`/api/v1/products/digital-assets/${asset.id}/file/`);
  };

  const openEdit = (asset: DigitalAsset) => {
    setForm({
      name: asset.name,
      download_limit: asset.download_limit?.toString() ?? '',
      access_days: asset.access_days?.toString() ?? '',
    });
    setEditing(asset);
  };

  const saveEdit = async () => {
    if (!editing) return;
    await api(`/api/v1/products/digital-assets/${editing.id}/`, {
      method: 'PATCH',
      body: {
        name: form.name,
        download_limit: toNumberOrNull(form.download_limit),
        access_days: toNumberOrNull(form.access_days),
      },
    });
    await refresh();
  };

  const assets = assetsQuery.data ?? [];

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ justifyContent: 'space-between', alignItems: { sm: 'center' } }}>
        <Typography sx={{ color: 'text.secondary' }}>{t('digitalFiles.hint')}</Typography>
        {editable && (
          <Button component="label" nativeButton={false} variant="outlined" startIcon={<CloudUploadOutlinedIcon />} disabled={busy}>
            {busy ? t('digitalFiles.uploading') : t('digitalFiles.upload')}
            <input hidden type="file" data-testid="digital-file-input" onChange={(event) => upload(event.target.files)} />
          </Button>
        )}
      </Stack>
      <QueryError error={assetsQuery.error} />
      {product.status === 'active' && assetsQuery.isSuccess && !assets.some((asset) => asset.is_active) && (
        <Alert severity="warning">{t('digitalFiles.noActiveFile')}</Alert>
      )}
      {assets.length > 0 && (
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>{t('digitalFiles.file')}</TableCell>
              <TableCell>{t('digitalFiles.policy')}</TableCell>
              <TableCell align="right">{t('digitalFiles.buyers')}</TableCell>
              <TableCell align="right" />
            </TableRow>
          </TableHead>
          <TableBody>
            {assets.map((asset) => (
              <TableRow key={asset.id}>
                <TableCell>
                  <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                    <Typography>{asset.name}</Typography>
                    <Chip size="small" label={`v${asset.version}`} />
                    {!asset.is_active && <Chip size="small" color="warning" label={t('digitalFiles.archived')} />}
                  </Stack>
                  <Typography variant="caption" sx={{ color: 'text.secondary' }}>
                    {asset.original_filename} · {formatBytes(asset.size_bytes)} · {formatDateTime(asset.updated_at)}
                  </Typography>
                </TableCell>
                <TableCell>
                  <Typography variant="body2">
                    {asset.download_limit === null
                      ? t('digitalFiles.unlimitedDownloads')
                      : t('digitalFiles.downloads', { count: asset.download_limit })}
                  </Typography>
                  <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                    {asset.access_days === null ? t('digitalFiles.noExpiry') : t('digitalFiles.days', { count: asset.access_days })}
                  </Typography>
                </TableCell>
                <TableCell align="right">{asset.delivery_count}</TableCell>
                <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                  <Tooltip title={t('digitalFiles.download')}>
                    <IconButton aria-label={t('digitalFiles.download')} onClick={() => download(asset)}>
                      <DownloadOutlinedIcon />
                    </IconButton>
                  </Tooltip>
                  {editable && (
                    <>
                      <Tooltip title={t('digitalFiles.newVersion')}>
                        <IconButton component="label" aria-label={t('digitalFiles.newVersion')} disabled={busy}>
                          <UploadFileOutlinedIcon />
                          <input hidden type="file" onChange={(event) => replace(asset, event.target.files)} />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title={t('common.edit')}>
                        <IconButton aria-label={t('common.edit')} onClick={() => openEdit(asset)}>
                          <EditOutlinedIcon />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title={t('common.delete')}>
                        <IconButton aria-label={t('common.delete')} onClick={() => void remove(asset)}>
                          <DeleteOutlineOutlinedIcon />
                        </IconButton>
                      </Tooltip>
                    </>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {assetsQuery.isSuccess && assets.length === 0 && <Typography sx={{ color: 'text.secondary' }}>{t('digitalFiles.empty')}</Typography>}
      <FormDialog
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={t('digitalFiles.editTitle')}
        submitLabel={t('common.save')}
        submitDisabled={!form.name.trim()}
        onSubmit={saveEdit}
        maxWidth="xs"
      >
        <TextField label={t('digitalFiles.name')} required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
        <TextField
          label={t('digitalFiles.downloadLimit')}
          type="number"
          value={form.download_limit}
          onChange={(event) => setForm({ ...form, download_limit: event.target.value })}
          helperText={t('digitalFiles.emptyMeansUnlimited')}
          slotProps={{ htmlInput: { min: 1 } }}
        />
        <TextField
          label={t('digitalFiles.accessDays')}
          type="number"
          value={form.access_days}
          onChange={(event) => setForm({ ...form, access_days: event.target.value })}
          helperText={t('digitalFiles.emptyMeansUnlimited')}
          slotProps={{ htmlInput: { min: 1 } }}
        />
        <Typography variant="caption" sx={{ color: 'text.secondary' }}>
          {t('digitalFiles.policyHint')}
        </Typography>
      </FormDialog>
    </Stack>
  );
}
