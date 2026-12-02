import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import CircularProgress from '@mui/material/CircularProgress';
import Divider from '@mui/material/Divider';
import Grid from '@mui/material/Grid';
import Link from '@mui/material/Link';
import Stack from '@mui/material/Stack';
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableHead from '@mui/material/TableHead';
import TableRow from '@mui/material/TableRow';
import Typography from '@mui/material/Typography';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link as RouterLink, useParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { Address, Order, OrderAllocation, OrderStatus } from '../../../api/types';
import PageContainer from '../../../layout/dashboard/PageContainer';
import StatusChip from '../../../components/StatusChip';
import QueryError from '../../../components/QueryError';
import { useSession } from '../../../session/SessionProvider';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { formatDateTime, formatMoney } from '../../../utils/format';
import { vatByRate } from '../../../utils/vat';
import InvoiceCard from './InvoiceCard';
import RefundsCard from './RefundsCard';
import DigitalDeliveriesCard from './DigitalDeliveriesCard';
import ShipmentsCard from './ShipmentsCard';

/** Mirrors ALLOWED_TRANSITIONS in backend/apps/orders/services.py. */
const NEXT_STATUSES: Record<OrderStatus, OrderStatus[]> = {
  draft: ['confirmed', 'cancelled'],
  confirmed: ['processing', 'cancelled'],
  processing: ['shipped', 'cancelled'],
  shipped: ['completed'],
  completed: ['refunded'],
  cancelled: [],
  refunded: [],
};

function AddressBlock({ title, address }: { title: string; address: Partial<Address> }) {
  const { t } = useTranslation();
  return (
    <Box>
      <Typography variant="subtitle2" gutterBottom>
        {title}
      </Typography>
      {address.line1 ? (
        <Typography variant="hint" sx={{ whiteSpace: 'pre-line' }}>
          {[
            [address.first_name, address.last_name].filter(Boolean).join(' '),
            address.company,
            [address.line1, address.line2].filter(Boolean).join(', '),
            `${address.postal_code ?? ''} ${address.city ?? ''}`.trim(),
            address.country_code,
            address.phone,
          ]
            .filter(Boolean)
            .join('\n')}
        </Typography>
      ) : (
        <Typography variant="hint">
          {t('orders.noAddress')}
        </Typography>
      )}
    </Box>
  );
}

/** Allocations grouped by warehouse, in the order the API lists them. */
function groupByWarehouse(allocations: readonly OrderAllocation[]): [string, OrderAllocation[]][] {
  const groups = new Map<string, OrderAllocation[]>();
  for (const allocation of allocations) groups.set(allocation.warehouse_name, [...(groups.get(allocation.warehouse_name) ?? []), allocation]);
  return [...groups];
}

export default function OrderDetailPage() {
  const { t } = useTranslation();
  const { orderId } = useParams();
  const { organization, can } = useSession();
  const dialogs = useDialogs();
  const notifications = useNotifications();
  const queryClient = useQueryClient();
  const queryKey = ['org', organization?.id, 'order', orderId];
  const orderQuery = useQuery({ queryKey, queryFn: () => api<Order>(`/api/v1/orders/${orderId}/`) });

  const onUpdated = (order: Order) => {
    queryClient.setQueryData(queryKey, order);
    void queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'orders'] });
    void queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'stats'] });
  };
  const onError = (error: Error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 6000 });

  const statusMutation = useMutation({
    mutationFn: (status: OrderStatus) => api<Order>(`/api/v1/orders/${orderId}/`, { method: 'PATCH', body: { status } }),
    onSuccess: (order) => {
      onUpdated(order);
      notifications.show(t('orders.statusUpdated'), { severity: 'success', autoHideDuration: 3000 });
    },
    onError,
  });
  const paidMutation = useMutation({
    mutationFn: () => api<Order>(`/api/v1/orders/${orderId}/mark-paid/`, { method: 'POST', body: {} }),
    onSuccess: (order) => {
      onUpdated(order);
      notifications.show(t('orders.paymentRecorded'), { severity: 'success', autoHideDuration: 3000 });
    },
    onError,
  });

  const order = orderQuery.data;
  const changeStatus = async (status: OrderStatus) => {
    if (status === 'cancelled' || status === 'refunded') {
      const confirmed = await dialogs.confirm(t(`orders.confirm.${status}`), {
        title: t(`orders.actions.${status}`),
        severity: 'error',
        okText: t(`orders.actions.${status}`),
      });
      if (!confirmed) return;
    }
    statusMutation.mutate(status);
  };

  const title = order ? t('orders.orderNumber', { number: order.number }) : t('orders.title');
  return (
    <PageContainer
      title={title}
      breadcrumbs={[{ title: t('orders.title'), path: '/orders' }, { title }]}
      actions={
        order && (
          <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1 }}>
            {order.payment_status === 'pending' && can('recordPayments') && (
              <Button variant="outlined" onClick={() => paidMutation.mutate()} disabled={paidMutation.isPending}>
                {t('orders.markPaid')}
              </Button>
            )}
            {can('manageOrders') &&
              NEXT_STATUSES[order.status].map((status) => (
                <Button
                  key={status}
                  variant={status === 'cancelled' || status === 'refunded' ? 'text' : 'contained'}
                  color={status === 'cancelled' || status === 'refunded' ? 'error' : 'primary'}
                  disabled={statusMutation.isPending}
                  onClick={() => void changeStatus(status)}
                >
                  {t(`orders.actions.${status}`)}
                </Button>
              ))}
          </Stack>
        )
      }
    >
      <QueryError error={orderQuery.error} onRetry={() => void orderQuery.refetch()} />
      {orderQuery.isPending && <CircularProgress />}
      {order && (
        <Grid container spacing={2}>
          <Grid size={{ xs: 12, md: 8 }}>
            <Card variant="outlined">
              <CardContent>
                <Stack direction="row" spacing={1} sx={{ mb: 2, flexWrap: 'wrap', gap: 1 }}>
                  <StatusChip kind="order" value={order.status} size="medium" />
                  <StatusChip kind="payment" value={order.payment_status} size="medium" />
                  <Typography variant="hint" sx={{ alignSelf: 'center' }}>
                    {t(`orders.sources.${order.source}`)} · {formatDateTime(order.created_at)}
                  </Typography>
                </Stack>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>{t('orders.product')}</TableCell>
                      <TableCell>SKU</TableCell>
                      <TableCell align="right">{t('common.quantity')}</TableCell>
                      <TableCell align="right">{t('orders.unitPrice')}</TableCell>
                      <TableCell align="right">{t('orders.lineTotal')}</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {order.items.map((item) => (
                      <TableRow key={item.id}>
                        <TableCell>
                          {item.product_name}
                          <Typography variant="caption" sx={{ display: 'block' }}>
                            {t(`products.types.${item.product_type}`)}
                          </Typography>
                        </TableCell>
                        <TableCell>{item.sku}</TableCell>
                        <TableCell align="right">{item.quantity}</TableCell>
                        <TableCell align="right">{formatMoney(item.unit_price, order.currency)}</TableCell>
                        <TableCell align="right">{formatMoney(item.line_total, order.currency)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                {order.allocations.length > 0 && (
                  <Stack component="section" aria-label={t('orders.pickList')} spacing={0.5} sx={{ mt: 2 }}>
                    <Typography variant="subtitle2">{t('orders.pickList')}</Typography>
                    {groupByWarehouse(order.allocations).map(([warehouse, lines]) => (
                      <Typography key={warehouse} variant="body2">
                        {warehouse}: {lines.map((line) => `${line.sku} × ${line.quantity}`).join(', ')}
                      </Typography>
                    ))}
                  </Stack>
                )}
                <Stack spacing={0.5} sx={{ mt: 2, ml: 'auto', maxWidth: 320 }}>
                  {Number(order.discount_total) > 0 && (
                    <Stack direction="row" sx={{ justifyContent: 'space-between' }}>
                      <Typography variant="hint">
                        {t('orders.discount')} ({order.discount_code})
                      </Typography>
                      <Typography>−{formatMoney(order.discount_total, order.currency)}</Typography>
                    </Stack>
                  )}
                  {order.source === 'checkout' && (
                    <Stack direction="row" sx={{ justifyContent: 'space-between' }}>
                      <Typography variant="hint">
                        {t('orders.shipping')} {order.shipping_method && `(${order.shipping_method_name || order.shipping_method})`}
                      </Typography>
                      <Typography>{formatMoney(order.shipping_total, order.currency)}</Typography>
                    </Stack>
                  )}
                  <Stack direction="row" sx={{ justifyContent: 'space-between' }}>
                    <Typography sx={{ fontWeight: 700 }}>{t('orders.total')}</Typography>
                    <Typography sx={{ fontWeight: 700 }}>{formatMoney(order.total, order.currency)}</Typography>
                  </Stack>
                  {Number(order.tax_total) > 0 && (
                    <Typography variant="caption" sx={{ textAlign: 'right' }}>
                      {t('orders.vatIncluded', { amount: formatMoney(order.tax_total, order.currency) })}
                {vatByRate(order.tax_breakdown, order.currency) && ` (${vatByRate(order.tax_breakdown, order.currency)})`}
                    </Typography>
                  )}
                </Stack>
              </CardContent>
            </Card>
          </Grid>
          <Grid size={{ xs: 12, md: 4 }}>
            <Stack spacing={2}>
              <Card variant="outlined">
                <CardContent>
                  <Stack spacing={2}>
                    <Box>
                      <Typography variant="subtitle2" gutterBottom>
                        {t('orders.customer')}
                      </Typography>
                      <Link component={RouterLink} to={`/customers/${order.customer.id}`} sx={{ display: 'block' }}>
                        {[order.customer.first_name, order.customer.last_name].filter(Boolean).join(' ') || order.customer.email}
                      </Link>
                      <Typography variant="hint">
                        {order.customer.email}
                      </Typography>
                    </Box>
                    <Divider />
                    <AddressBlock title={t('orders.shippingAddress')} address={order.shipping_address} />
                    <AddressBlock title={t('orders.billingAddress')} address={order.billing_address} />
                    {order.digital_delivery_consent_at && (
                      <Typography variant="body2">{t('orders.digitalConsent', { date: formatDateTime(order.digital_delivery_consent_at) })}</Typography>
                    )}
                    {order.invoice_requested && (
                      <Typography variant="body2">
                        {t('orders.invoiceRequested')}
                        {order.buyer_tax_id && ` · NIP ${order.buyer_tax_id}`}
                      </Typography>
                    )}
                  </Stack>
                </CardContent>
              </Card>
              <ShipmentsCard order={order} onChanged={() => void queryClient.invalidateQueries({ queryKey })} />
              <InvoiceCard order={order} onIssued={() => void queryClient.invalidateQueries({ queryKey })} />
              <RefundsCard order={order} onRefunded={() => void queryClient.invalidateQueries({ queryKey })} />
              <DigitalDeliveriesCard order={order} />
              <Card variant="outlined">
                <CardContent>
                  <Typography variant="subtitle2" gutterBottom>
                    {t('orders.history')}
                  </Typography>
                  <Stack spacing={1}>
                    {order.status_history.map((change, index) => (
                      <Box key={index}>
                        <Typography variant="body2">
                          {change.from_status ? `${t(`status.order.${change.from_status}`)} → ` : ''}
                          {t(`status.order.${change.to_status}`)}
                        </Typography>
                        <Typography variant="caption">
                          {formatDateTime(change.created_at)} · {change.changed_by === 'customer' ? t('orders.byCustomer') : change.changed_by}
                        </Typography>
                      </Box>
                    ))}
                  </Stack>
                </CardContent>
              </Card>
            </Stack>
          </Grid>
        </Grid>
      )}
    </PageContainer>
  );
}
