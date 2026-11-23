import * as React from 'react';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import Dialog from '@mui/material/Dialog';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { DeliveryAction, DigitalDelivery, DigitalDeliveryDetail, Order } from '../../../api/types';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { useSession } from '../../../session/SessionProvider';
import { formatDate, formatDateTime } from '../../../utils/format';

/** Files granted to the buyer of a paid order, with their download counters. */
export default function DigitalDeliveriesCard({ order }: { order: Order }) {
  const { t } = useTranslation();
  const { organization, can } = useSession();
  const notifications = useNotifications();
  const queryClient = useQueryClient();
  const hasDigital = order.items.some((item) => item.product_type === 'digital');
  const queryKey = ['org', organization?.id, 'order', order.id, 'digital-deliveries'];
  const deliveriesQuery = useQuery({
    queryKey,
    queryFn: () => api<DigitalDelivery[]>(`/api/v1/orders/${order.id}/digital-deliveries/`),
    enabled: hasDigital,
  });
  const [history, setHistory] = React.useState<DigitalDeliveryDetail | null>(null);
  const [busy, setBusy] = React.useState(false);
  if (!hasDigital) return null;

  const editable = can('manageOrders');
  const paid = order.payment_status === 'paid' || order.payment_status === 'partially_refunded';
  const deliveries = deliveriesQuery.data ?? [];

  const act = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await action();
      await queryClient.invalidateQueries({ queryKey });
    } catch (error) {
      notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
    } finally {
      setBusy(false);
    }
  };

  const change = (delivery: DigitalDelivery, action: DeliveryAction) =>
    act(() => api(`/api/v1/orders/digital-deliveries/${delivery.id}/`, { method: 'PATCH', body: { action } }));

  const showHistory = (delivery: DigitalDelivery) =>
    act(async () => setHistory(await api<DigitalDeliveryDetail>(`/api/v1/orders/digital-deliveries/${delivery.id}/`)));

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack spacing={1.5}>
          <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
            <Typography variant="subtitle2">{t('deliveries.title')}</Typography>
            {editable && paid && order.source === 'checkout' && (
              <Button size="small" disabled={busy} onClick={() => void act(() => api(`/api/v1/orders/${order.id}/digital-deliveries/`, { method: 'POST' }))}>
                {t('deliveries.grantMissing')}
              </Button>
            )}
          </Stack>
          {deliveriesQuery.isSuccess && deliveries.length === 0 && (
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
              {order.source === 'checkout' ? (paid ? t('deliveries.noneYet') : t('deliveries.afterPayment')) : t('deliveries.panelOrder')}
            </Typography>
          )}
          {deliveries.map((delivery) => (
            <Box key={delivery.id}>
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                <Typography variant="body2">{delivery.asset_name}</Typography>
                <Chip
                  size="small"
                  color={delivery.unavailable_reason ? 'default' : 'success'}
                  label={delivery.unavailable_reason ? t(`deliveries.reasons.${delivery.unavailable_reason}`) : t('deliveries.available')}
                />
              </Stack>
              <Typography variant="caption" sx={{ color: 'text.secondary', display: 'block' }}>
                {delivery.download_limit === null
                  ? t('deliveries.usedUnlimited', { used: delivery.downloads_used })
                  : t('deliveries.used', { used: delivery.downloads_used, limit: delivery.download_limit })}
                {' · '}
                {delivery.expires_at ? t('deliveries.until', { date: formatDate(delivery.expires_at) }) : t('digitalFiles.noExpiry')}
                {delivery.last_download_at && ` · ${t('deliveries.last', { date: formatDateTime(delivery.last_download_at) })}`}
              </Typography>
              <Stack direction="row" spacing={0.5} sx={{ mt: 0.5 }}>
                <Button size="small" color="inherit" disabled={busy} onClick={() => void showHistory(delivery)}>
                  {t('deliveries.history')}
                </Button>
                {editable && delivery.status === 'active' && (
                  <Button size="small" disabled={busy} onClick={() => void change(delivery, 'renew')}>
                    {t('deliveries.renew')}
                  </Button>
                )}
                {editable && (
                  <Button
                    size="small"
                    color={delivery.status === 'active' ? 'error' : 'primary'}
                    disabled={busy}
                    onClick={() => void change(delivery, delivery.status === 'active' ? 'revoke' : 'restore')}
                  >
                    {delivery.status === 'active' ? t('deliveries.revoke') : t('deliveries.restore')}
                  </Button>
                )}
              </Stack>
            </Box>
          ))}
        </Stack>
      </CardContent>
      <Dialog open={history !== null} onClose={() => setHistory(null)} fullWidth maxWidth="sm">
        <DialogTitle>{t('deliveries.historyTitle', { name: history?.asset_name ?? '' })}</DialogTitle>
        <DialogContent>
          {history?.revoked_reason && (
            <Typography variant="body2" sx={{ mb: 1 }}>
              {history.revoked_reason}
            </Typography>
          )}
          {history?.downloads.length === 0 && <Typography sx={{ color: 'text.secondary' }}>{t('deliveries.noDownloads')}</Typography>}
          <Stack spacing={1}>
            {history?.downloads.map((record) => (
              <Box key={record.id}>
                <Typography variant="body2">
                  {formatDateTime(record.created_at)} · v{record.asset_version} · {record.ip_network || '—'}
                </Typography>
                <Typography variant="caption" sx={{ color: 'text.secondary' }}>
                  {record.user_agent}
                </Typography>
              </Box>
            ))}
          </Stack>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
