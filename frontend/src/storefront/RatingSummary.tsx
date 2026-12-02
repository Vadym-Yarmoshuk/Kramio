import Rating from '@mui/material/Rating';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { useTranslation } from 'react-i18next';
import type { CatalogProduct } from './api';

/** Stars and "4.5 (12)" for a product with published reviews; nothing without them (plan U3.11). */
export default function RatingSummary({ rating, size = 'small' }: { rating: CatalogProduct['rating']; size?: 'small' | 'medium' }) {
  const { t } = useTranslation();
  if (!rating.count || rating.average === null) return null;
  const label = t('reviews.summary', { average: rating.average, count: rating.count });
  return (
    <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center' }}>
      <Rating value={Number(rating.average)} precision={0.1} size={size} readOnly getLabelText={() => label} />
      <Typography variant="body2" color="textSecondary" aria-hidden>
        {rating.average} ({rating.count})
      </Typography>
    </Stack>
  );
}
