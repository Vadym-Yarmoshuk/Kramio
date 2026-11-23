import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import DownloadRoundedIcon from '@mui/icons-material/DownloadRounded';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { formatBytes, formatDate } from '../utils/format';
import type { DownloadLink, PublicDownload } from './api';

interface Props {
  /** `/api/v1/storefront/stores/<store>/orders/<order>/` */
  orderUrl: string;
  token: string;
}

/** The buyer's files. Each click asks for a short-lived link; each download counts. */
export default function DownloadsSection({ orderUrl, token }: Props) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const headers = { 'X-Order-Token': token };
  const queryKey = ['storefront', orderUrl, 'downloads'];
  const downloadsQuery = useQuery({
    queryKey,
    queryFn: () => api<PublicDownload[]>(`${orderUrl}downloads/`, { headers }),
    // Files are granted by a background job right after the payment; check a few times.
    refetchInterval: (query) => (query.state.data?.length || query.state.dataUpdateCount >= 10 ? false : 3000),
  });
  const download = useMutation({
    mutationFn: (item: PublicDownload) =>
      api<DownloadLink>(`${orderUrl}downloads/${item.id}/link/`, { method: 'POST', headers }),
    onSuccess: (link) => {
      window.location.assign(link.url);
      // The counter changes when the browser fetches the file; refresh shortly after.
      window.setTimeout(() => void queryClient.invalidateQueries({ queryKey }), 1500);
    },
  });

  const items = downloadsQuery.data ?? [];
  if (items.length === 0) return null;

  return (
    <Stack spacing={1.5}>
      <Typography sx={{ fontWeight: 700 }}>{t('downloads.title')}</Typography>
      {download.error && <Alert severity="error">{download.error.message}</Alert>}
      {items.map((item) => (
        <Stack
          key={item.id}
          direction={{ xs: 'column', sm: 'row' }}
          spacing={1}
          sx={{ justifyContent: 'space-between', alignItems: { sm: 'center' } }}
        >
          <div>
            <Typography>{item.name}</Typography>
            <Typography variant="caption" sx={{ color: 'text.secondary' }}>
              {item.filename} · {formatBytes(item.size_bytes)}
              {item.downloads_left !== null && ` · ${t('downloads.left', { count: item.downloads_left })}`}
              {item.expires_at && ` · ${t('downloads.until', { date: formatDate(item.expires_at) })}`}
            </Typography>
          </div>
          {item.unavailable_reason ? (
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
              {t(`deliveries.reasons.${item.unavailable_reason}`)}
            </Typography>
          ) : (
            <Button
              variant="contained"
              startIcon={<DownloadRoundedIcon />}
              disabled={download.isPending}
              onClick={() => download.mutate(item)}
            >
              {t('downloads.download')}
            </Button>
          )}
        </Stack>
      ))}
    </Stack>
  );
}
