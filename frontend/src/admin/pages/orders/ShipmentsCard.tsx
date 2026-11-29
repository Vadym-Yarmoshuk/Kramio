import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Divider from '@mui/material/Divider';
import Link from '@mui/material/Link';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import LocalShippingOutlinedIcon from '@mui/icons-material/LocalShippingOutlined';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { Order, Shipment, ShipmentOptions } from '../../../api/types';
import StatusChip from '../../../components/StatusChip';
import { useSession } from '../../../session/SessionProvider';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { formatDateTime } from '../../../utils/format';

const SHIPPABLE = new Set(['processing', 'shipped']);
const FINAL = new Set(['failed', 'delivered', 'returned', 'cancelled']);

/** The order's parcels: create one at the carrier (or record a tracking number), print the label, follow the tracking. */
export default function ShipmentsCard({ order, onChanged }: { order: Order; onChanged: () => void }) {
  const { t } = useTranslation();
  const { organization, can } = useSession();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const base = `/api/v1/orders/${order.id}/shipments/`;
  const queryKey = ['org', organization?.id, 'order', order.id, 'shipments'];
  const shipmentsQuery = useQuery({ queryKey, queryFn: () => api<Shipment[]>(base), enabled: !!order.shipping_method });
  const optionsQuery = useQuery({
    queryKey: ['org', organization?.id, 'order', order.id, 'shipment-options'],
    queryFn: () => api<ShipmentOptions>(`${base}options/`),
    enabled: !!order.shipping_method,
  });
  const [form, setForm] = React.useState({ parcel: '', tracking_number: '', tracking_url: '' });

  const changed = async (message?: string) => {
    await queryClient.invalidateQueries({ queryKey });
    onChanged();
    if (message) notifications.show(message, { severity: 'success', autoHideDuration: 3000 });
  };
  const fail = (error: Error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 8000 });
  const create = useMutation({
    mutationFn: () => api<Shipment>(base, { method: 'POST', body: form }),
    onSuccess: async (shipment) => {
      setForm({ parcel: '', tracking_number: '', tracking_url: '' });
      if (shipment.status === 'failed') {
        await changed();
        fail(new Error(t('shipments.failed', { reason: shipment.failure_reason })));
      } else await changed(t('shipments.created'));
    },
    onError: fail,
  });
  const action = useMutation({
    mutationFn: ({ shipment, path, body }: { shipment: Shipment; path: string; body?: object }) =>
      api<Shipment>(`/api/v1/shipping/shipments/${shipment.id}/${path}/`, { method: 'POST', body }),
    onSuccess: () => changed(),
    onError: fail,
  });

  if (!order.shipping_method) return null;
  const options = optionsQuery.data;
  const parcels = options?.service?.parcels ?? [];
  const manual = !!options?.carrier?.manual_status;
  const canCreate = can('manageOrders') && SHIPPABLE.has(order.status) && !!options?.available;
  const shipments = shipmentsQuery.data ?? [];

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack spacing={1.5}>
          <Typography variant="subtitle2">{t('shipments.title')}</Typography>
          {options && (
            <Typography variant="hint">
              {options.carrier && options.service ? `${options.carrier.name}: ${options.service.name}` : options.reason}
            </Typography>
          )}
          {order.pickup_point && (
            <Typography variant="body2">
              {t('pickupPoints.chosen', { point: [order.pickup_point.name, ...order.pickup_point.address].join(', ') })}
            </Typography>
          )}
          {options && !options.available && options.carrier && <Alert severity="warning">{options.reason}</Alert>}

          {shipments.map((shipment) => (
            <Stack key={shipment.id} spacing={1}>
              <Divider />
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }} useFlexGap>
                <StatusChip kind="shipment" value={shipment.status} />
                {shipment.tracking_number &&
                  (shipment.tracking_url ? (
                    <Link href={shipment.tracking_url} target="_blank" rel="noreferrer" variant="body2">
                      {shipment.tracking_number}
                    </Link>
                  ) : (
                    <Typography variant="body2">{shipment.tracking_number}</Typography>
                  ))}
              </Stack>
              {shipment.status === 'failed' && <Alert severity="error">{shipment.failure_reason}</Alert>}
              {shipment.events.length > 0 && (
                <Stack spacing={0.25}>
                  {shipment.events.map((event) => (
                    <Typography key={`${event.status}-${event.occurred_at}`} variant="caption">
                      {formatDateTime(event.occurred_at)} · {t(`status.shipment.${event.status}`)}
                      {event.description && ` · ${event.description}`}
                    </Typography>
                  ))}
                </Stack>
              )}
              <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap' }} useFlexGap>
                {shipment.has_label && (
                  <Button size="small" variant="outlined" href={`/api/v1/shipping/shipments/${shipment.id}/label/`}>
                    {t('shipments.label')}
                  </Button>
                )}
                {can('manageOrders') && !shipment.manual_status && !FINAL.has(shipment.status) && (
                  <Button size="small" disabled={action.isPending} onClick={() => action.mutate({ shipment, path: 'refresh' })}>
                    {t('shipments.refresh')}
                  </Button>
                )}
                {can('manageOrders') && shipment.manual_status && !FINAL.has(shipment.status) && (
                  <Button
                    size="small"
                    disabled={action.isPending}
                    onClick={() => action.mutate({ shipment, path: 'status', body: { status: 'delivered' } })}
                  >
                    {t('shipments.markDelivered')}
                  </Button>
                )}
              </Stack>
            </Stack>
          ))}

          {canCreate && (
            <Stack
              component="form"
              spacing={1.5}
              onSubmit={(event: React.FormEvent) => {
                event.preventDefault();
                create.mutate();
              }}
            >
              <Divider />
              {parcels.length > 0 && (
                <TextField
                  select
                  size="small"
                  required
                  label={t('shipments.parcel')}
                  value={form.parcel}
                  onChange={(event) => setForm({ ...form, parcel: event.target.value })}
                >
                  {parcels.map(([code, name]) => (
                    <MenuItem key={code} value={code}>
                      {name}
                    </MenuItem>
                  ))}
                </TextField>
              )}
              {manual && (
                <>
                  <TextField
                    size="small"
                    label={t('shipments.trackingNumber')}
                    value={form.tracking_number}
                    onChange={(event) => setForm({ ...form, tracking_number: event.target.value })}
                  />
                  <TextField
                    size="small"
                    type="url"
                    label={t('shipments.trackingUrl')}
                    placeholder="https://"
                    value={form.tracking_url}
                    onChange={(event) => setForm({ ...form, tracking_url: event.target.value })}
                  />
                </>
              )}
              <Button
                type="submit"
                variant="outlined"
                size="small"
                startIcon={<LocalShippingOutlinedIcon />}
                disabled={create.isPending || (parcels.length > 0 && !form.parcel)}
                sx={{ alignSelf: 'start' }}
              >
                {manual ? t('shipments.record') : t('shipments.create')}
              </Button>
            </Stack>
          )}
        </Stack>
      </CardContent>
    </Card>
  );
}
