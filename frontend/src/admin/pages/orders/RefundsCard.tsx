import * as React from 'react';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { Order, Refund } from '../../../api/types';
import FormDialog from '../../../components/FormDialog';
import StatusChip from '../../../components/StatusChip';
import { useSession } from '../../../session/SessionProvider';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { formatDateTime, formatMoney } from '../../../utils/format';

/** Refunds of a paid order: history and a form for a full or partial refund. */
export default function RefundsCard({ order, onRefunded }: { order: Order; onRefunded: () => void }) {
  const { t } = useTranslation();
  const { organization, can } = useSession();
  const notifications = useNotifications();
  const queryClient = useQueryClient();
  const queryKey = ['org', organization?.id, 'order', order.id, 'refunds'];
  const refundsQuery = useQuery({ queryKey, queryFn: () => api<Refund[]>(`/api/v1/orders/${order.id}/refunds/`) });
  const [open, setOpen] = React.useState(false);
  const [form, setForm] = React.useState({ amount: '', reason: '' });

  const refundable = Number(order.refundable_amount);
  const refunds = refundsQuery.data ?? [];
  if (!can('recordPayments') || (refundable <= 0 && refunds.length === 0)) return null;

  const submit = async () => {
    const refund = await api<Refund>(`/api/v1/orders/${order.id}/refunds/`, { method: 'POST', body: form });
    await queryClient.invalidateQueries({ queryKey });
    onRefunded();
    if (refund.status === 'failed') {
      throw new Error(t('refunds.providerFailed', { reason: refund.failure_reason }));
    }
    notifications.show(t('refunds.done'), { severity: 'success', autoHideDuration: 3000 });
  };

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack spacing={1.5}>
          <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
            <Typography variant="subtitle2">{t('refunds.title')}</Typography>
            {refundable > 0 && (
              <Button
                size="small"
                onClick={() => {
                  setForm({ amount: order.refundable_amount, reason: '' });
                  setOpen(true);
                }}
              >
                {t('refunds.refund')}
              </Button>
            )}
          </Stack>
          <Typography variant="hint">
            {t('refunds.refundable', { amount: formatMoney(order.refundable_amount, order.currency) })}
          </Typography>
          {refunds.map((refund) => (
            <Box key={refund.id}>
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                <Typography variant="body2">{formatMoney(refund.amount, refund.currency)}</Typography>
                <StatusChip kind="refund" value={refund.status} />
              </Stack>
              <Typography variant="caption">
                {formatDateTime(refund.created_at)} · {refund.reason}
                {refund.failure_reason && ` · ${refund.failure_reason}`}
              </Typography>
            </Box>
          ))}
        </Stack>
      </CardContent>
      <FormDialog
        open={open}
        onClose={() => setOpen(false)}
        title={t('refunds.refund')}
        submitLabel={t('refunds.refund')}
        submitDisabled={!form.amount || !form.reason}
        onSubmit={submit}
        maxWidth="xs"
      >
        <TextField
          label={t('refunds.amount')}
          type="number"
          required
          autoFocus
          value={form.amount}
          onChange={(event) => setForm({ ...form, amount: event.target.value })}
          slotProps={{ htmlInput: { min: 0.01, max: refundable, step: 0.01 } }}
          helperText={t('refunds.refundable', { amount: formatMoney(order.refundable_amount, order.currency) })}
        />
        <TextField
          label={t('refunds.reason')}
          required
          value={form.reason}
          onChange={(event) => setForm({ ...form, reason: event.target.value })}
        />
        <Typography variant="caption">
          {t('refunds.manualHint')}
        </Typography>
        {order.invoice && (
          <Alert severity="info">{t('invoices.refundCorrection', { number: order.invoice.number })}</Alert>
        )}
      </FormDialog>
    </Card>
  );
}
