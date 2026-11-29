import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import ReceiptLongOutlinedIcon from '@mui/icons-material/ReceiptLongOutlined';
import { useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { Order } from '../../../api/types';
import { useSession } from '../../../session/SessionProvider';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import { formatDate } from '../../../utils/format';

const INVOICEABLE = new Set(['paid', 'partially_refunded']);

/** The order's invoice: download it, or issue it once the order is paid. */
export default function InvoiceCard({ order, onIssued }: { order: Order; onIssued: () => void }) {
  const { t } = useTranslation();
  const { can } = useSession();
  const notifications = useNotifications();
  const issue = useMutation({
    mutationFn: () => api(`/api/v1/orders/${order.id}/invoice/`, { method: 'POST' }),
    onSuccess: () => {
      onIssued();
      notifications.show(t('invoices.issued'), { severity: 'success', autoHideDuration: 3000 });
    },
    onError: (error: Error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 8000 }),
  });
  const canIssue = can('recordPayments') && INVOICEABLE.has(order.payment_status);
  if (!order.invoice && !canIssue) return null;

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack spacing={1.5}>
          <Typography variant="subtitle2">{t('invoices.title')}</Typography>
          {order.invoice ? (
            <>
              <Typography variant="body2">
                {t('invoices.number', { number: order.invoice.number, date: formatDate(order.invoice.issue_date) })}
              </Typography>
              <Button
                variant="outlined"
                size="small"
                startIcon={<ReceiptLongOutlinedIcon />}
                href={`/api/v1/orders/${order.id}/invoice/pdf/`}
                sx={{ alignSelf: 'start' }}
              >
                {t('invoices.downloadPdf')}
              </Button>
            </>
          ) : (
            <>
              <Typography variant="hint">{order.invoice_requested ? t('invoices.requested') : t('invoices.none')}</Typography>
              <Button variant="outlined" size="small" onClick={() => issue.mutate()} disabled={issue.isPending} sx={{ alignSelf: 'start' }}>
                {t('invoices.issue')}
              </Button>
            </>
          )}
        </Stack>
      </CardContent>
    </Card>
  );
}
