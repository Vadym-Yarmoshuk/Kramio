import Chip, { type ChipProps } from '@mui/material/Chip';
import { useTranslation } from 'react-i18next';

type Kind = 'order' | 'payment' | 'product' | 'store' | 'member' | 'refund' | 'shipment';

const COLORS: Record<string, ChipProps['color']> = {
  active: 'success',
  paid: 'success',
  succeeded: 'success',
  partially_refunded: 'info',
  completed: 'success',
  shipped: 'info',
  processing: 'info',
  confirmed: 'primary',
  pending: 'warning',
  draft: 'default',
  failed: 'error',
  suspended: 'error',
  cancelled: 'default',
  refunded: 'default',
  archived: 'default',
  not_required: 'default',
  created: 'primary',
  in_transit: 'info',
  ready_for_pickup: 'info',
  delivered: 'success',
  returned: 'default',
};

/** Translated, colour-coded status. Labels live under `status.<kind>.<value>`. */
export default function StatusChip({ kind, value, size = 'small' }: { kind: Kind; value: string; size?: ChipProps['size'] }) {
  const { t } = useTranslation();
  return (
    <Chip
      size={size}
      variant="outlined"
      color={COLORS[value] ?? 'default'}
      label={t(`status.${kind}.${value}`, { defaultValue: value })}
    />
  );
}
