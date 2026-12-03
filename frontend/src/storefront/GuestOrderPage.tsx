import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CircularProgress from '@mui/material/CircularProgress';
import Container from '@mui/material/Container';
import Divider from '@mui/material/Divider';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import ReceiptLongOutlinedIcon from '@mui/icons-material/ReceiptLongOutlined';
import LocalShippingOutlinedIcon from '@mui/icons-material/LocalShippingOutlined';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { useStoreId } from './storeAddress';
import { api } from '../api/client';
import QueryError from '../components/QueryError';
import StatusChip from '../components/StatusChip';
import { formatMoney } from '../utils/format';
import { downloadFile, invoiceFilename } from '../utils/download';
import { vatByRate } from '../utils/vat';
import { type CheckoutOptions, type GuestOrder, storefrontBase } from './api';
import { useStoreTitle } from './useStoreTitle';
import DownloadsSection from './DownloadsSection';
import { pointLabel } from './PickupPointPicker';

/** Order status page for guests. Access needs the token from the URL fragment (`#token=`). */
export default function GuestOrderPage() {
  const { t } = useTranslation();
  const { orderId = '' } = useParams();
  const storeId = useStoreId();
  useStoreTitle(storeId);
  const queryClient = useQueryClient();
  const token = React.useMemo(() => new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '', []);
  const url = `${storefrontBase(storeId)}/orders/${orderId}/`;
  const queryKey = ['storefront', storeId, 'order', orderId];
  const orderQuery = useQuery({
    queryKey,
    queryFn: () => api<GuestOrder>(url, { headers: { 'X-Order-Token': token } }),
  });
  const simulate = useMutation({
    mutationFn: (result: 'succeeded' | 'failed') =>
      api<GuestOrder>(`${url}simulate-payment/`, { method: 'POST', headers: { 'X-Order-Token': token }, body: { result } }),
    onSuccess: (order) => queryClient.setQueryData(queryKey, order),
  });
  const order = orderQuery.data;
  const downloadInvoice = useMutation({
    // The invoice, or one of its corrections when `id` is given.
    mutationFn: ({ number, id }: { number: string; id?: string }) =>
      downloadFile(id ? `${url}invoice/corrections/${id}/` : `${url}invoice/`, invoiceFilename(number), { 'X-Order-Token': token }),
  });
  const canRetry = order?.payment_status === 'failed' && order.status === 'confirmed';
  const optionsQuery = useQuery({
    queryKey: ['storefront', storeId, 'checkout-options'],
    queryFn: () => api<CheckoutOptions>(`${storefrontBase(storeId)}/checkout/options/`),
    enabled: canRetry,
  });
  const retry = useMutation({
    mutationFn: (paymentMethod: string) =>
      api<GuestOrder>(`${url}payment/retry/`, { method: 'POST', headers: { 'X-Order-Token': token }, body: { payment_method: paymentMethod } }),
    onSuccess: (updated) => {
      if (updated.payment?.type === 'online' && updated.payment.redirect_url) {
        window.location.assign(updated.payment.redirect_url);
        return;
      }
      queryClient.setQueryData(queryKey, updated);
    },
  });

  return (
    <Container maxWidth="sm" sx={{ pb: 8 }}>
      <QueryError error={orderQuery.error ?? simulate.error ?? retry.error ?? downloadInvoice.error} />
      {orderQuery.isPending && <CircularProgress />}
      {order && (
        <Card variant="outlined" sx={{ p: { xs: 2.5, sm: 4 } }}>
          <Stack spacing={2.5}>
            <div>
              <Typography variant="overline" color="primary">
                {t('orders.orderNumber', { number: order.number })}
              </Typography>
              <Typography variant="h4">{t('guestOrder.thanks')}</Typography>
              <Typography variant="hint" sx={{ mt: 1 }}>{t('guestOrder.confirmationSent', { email: order.email })}</Typography>
              <Stack direction="row" spacing={1} sx={{ mt: 1.5 }}>
                <StatusChip kind="order" value={order.status} />
                <StatusChip kind="payment" value={order.payment_status} />
              </Stack>
            </div>

            {order.payment?.type === 'bank_transfer' && (
              <Alert severity="info" icon={false}>
                <Typography sx={{ fontWeight: 700, mb: 1 }}>{t('guestOrder.payByTransfer')}</Typography>
                <Typography variant="body2">{t('guestOrder.recipient')}: {order.payment.recipient}</Typography>
                <Typography variant="body2">{t('guestOrder.account')}: {order.payment.account}</Typography>
                <Typography variant="body2">{t('guestOrder.title')}: {order.payment.title}</Typography>
                <Typography variant="body2">{t('guestOrder.amount')}: {formatMoney(order.payment.amount, order.payment.currency)}</Typography>
                <Typography variant="body2">{t('guestOrder.dueDate')}: {order.payment.due_date}</Typography>
              </Alert>
            )}
            {order.payment?.type === 'online' && order.payment.redirect_url && (
              <Alert severity="info" icon={false}>
                <Typography sx={{ mb: 1.5 }}>{t('guestOrder.payOnlineHint')}</Typography>
                <Button variant="contained" href={order.payment.redirect_url}>
                  {t('guestOrder.payNow', { amount: formatMoney(order.payment.amount, order.currency) })}
                </Button>
              </Alert>
            )}
            {order.can_simulate_payment && (
              <Alert severity="warning" icon={false}>
                <Typography sx={{ fontWeight: 700, mb: 1 }}>{t('guestOrder.simulatorTitle')}</Typography>
                <Typography variant="body2" sx={{ mb: 1.5 }}>
                  {t('guestOrder.simulatorHint')}
                </Typography>
                <Stack direction="row" spacing={1}>
                  <Button variant="contained" disabled={simulate.isPending} onClick={() => simulate.mutate('succeeded')}>
                    {t('guestOrder.pay', { amount: formatMoney(order.total, order.currency) })}
                  </Button>
                  <Button color="inherit" disabled={simulate.isPending} onClick={() => simulate.mutate('failed')}>
                    {t('guestOrder.simulateFailure')}
                  </Button>
                </Stack>
              </Alert>
            )}
            {order.payment_status === 'paid' && <Alert severity="success">{t('guestOrder.paid')}</Alert>}
            {order.payment_status === 'failed' && <Alert severity="error">{t('guestOrder.failed')}</Alert>}
            {canRetry && optionsQuery.data && (
              <Stack spacing={1}>
                <Typography sx={{ fontWeight: 700 }}>{t('guestOrder.retryTitle')}</Typography>
                <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
                  {optionsQuery.data.payment_methods.map((method) => (
                    <Button key={method.code} variant="outlined" disabled={retry.isPending} onClick={() => retry.mutate(method.code)}>
                      {t(`payment.${method.code}`, { defaultValue: method.name })}
                    </Button>
                  ))}
                </Stack>
              </Stack>
            )}
            {order.payment_status === 'cancelled' && order.status === 'cancelled' && (
              <Alert severity="warning">{t('guestOrder.expired')}</Alert>
            )}
            {(order.payment_status === 'paid' || order.payment_status === 'partially_refunded') && (
              <DownloadsSection orderUrl={url} token={token} />
            )}
            {order.pickup_point && (
              <Typography variant="body2">{t('pickupPoints.chosen', { point: pointLabel(order.pickup_point) })}</Typography>
            )}
            {order.shipments.map((shipment) => (
              <Alert key={shipment.id} severity="info" icon={<LocalShippingOutlinedIcon />}>
                <Typography variant="body2">
                  {t('shipments.parcelLine', { carrier: shipment.carrier_name, status: t(`status.shipment.${shipment.status}`) })}
                </Typography>
                {shipment.tracking_number && (
                  <Typography variant="body2">
                    {t('shipments.trackingNumber')}:{' '}
                    {shipment.tracking_url ? (
                      <a href={shipment.tracking_url} target="_blank" rel="noreferrer">
                        {shipment.tracking_number}
                      </a>
                    ) : (
                      shipment.tracking_number
                    )}
                  </Typography>
                )}
              </Alert>
            ))}

            <Divider />
            <Stack spacing={1}>
              {order.items.map((item) => (
                <Stack key={item.sku} direction="row" sx={{ justifyContent: 'space-between' }} spacing={2}>
                  <Typography>
                    {item.product_name} × {item.quantity}
                  </Typography>
                  <Typography>{formatMoney(item.line_total, order.currency)}</Typography>
                </Stack>
              ))}
              {Number(order.discount_total) > 0 && (
                <Stack direction="row" sx={{ justifyContent: 'space-between' }}>
                  <Typography variant="hint">
                    {t('checkout.discount.line')}: {order.discount_code}
                  </Typography>
                  <Typography>−{formatMoney(order.discount_total, order.currency)}</Typography>
                </Stack>
              )}
              {order.shipping_method && (
                <Stack direction="row" sx={{ justifyContent: 'space-between' }}>
                  <Typography variant="hint">
                    {t('checkout.delivery')}: {order.shipping_method.name}
                  </Typography>
                  <Typography>{formatMoney(order.shipping_total, order.currency)}</Typography>
                </Stack>
              )}
              <Divider />
              <Stack direction="row" sx={{ justifyContent: 'space-between' }}>
                <Typography sx={{ fontWeight: 700 }}>{t('checkout.total')}</Typography>
                <Typography sx={{ fontWeight: 700 }}>{formatMoney(order.total, order.currency)}</Typography>
              </Stack>
              <Typography variant="caption">
                {t('orders.vatIncluded', { amount: formatMoney(order.tax_total, order.currency) })}
                {vatByRate(order.tax_breakdown, order.currency) && ` (${vatByRate(order.tax_breakdown, order.currency)})`}
              </Typography>
            </Stack>
            {order.invoice && (
              <Stack direction="row" useFlexGap spacing={1} sx={{ flexWrap: 'wrap' }}>
                <Button
                  variant="outlined"
                  startIcon={<ReceiptLongOutlinedIcon />}
                  onClick={() => downloadInvoice.mutate({ number: order.invoice?.number ?? '' })}
                  disabled={downloadInvoice.isPending}
                >
                  {t('invoices.download', { number: order.invoice.number })}
                </Button>
                {order.invoice.corrections.map((correction) => (
                  <Button
                    key={correction.id}
                    variant="outlined"
                    startIcon={<ReceiptLongOutlinedIcon />}
                    onClick={() => downloadInvoice.mutate({ number: correction.number, id: correction.id })}
                    disabled={downloadInvoice.isPending}
                  >
                    {t('invoices.downloadCorrection', { number: correction.number })}
                  </Button>
                ))}
              </Stack>
            )}
            <Typography variant="caption">
              {t('guestOrder.bookmark')}
            </Typography>
          </Stack>
        </Card>
      )}
    </Container>
  );
}
