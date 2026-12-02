import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Divider from '@mui/material/Divider';
import Pagination from '@mui/material/Pagination';
import Rating from '@mui/material/Rating';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import VerifiedOutlinedIcon from '@mui/icons-material/VerifiedOutlined';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocation } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import QueryError from '../components/QueryError';
import { ReplyBox } from '../theme/layout';
import { formatDate } from '../utils/format';
import { accountLoginUrl, type CatalogProduct, type ProductReviews as Reviews, storefrontBase } from './api';
import RatingSummary from './RatingSummary';

const reviewsUrl = (storeId: string, productId: string) => `${storefrontBase(storeId)}/products/${productId}/reviews/`;

function ReviewForm({ storeId, productId, onSent }: { storeId: string; productId: string; onSent: () => Promise<void> }) {
  const { t } = useTranslation();
  const [form, setForm] = React.useState({ rating: 0, title: '', body: '' });
  const [error, setError] = React.useState('');
  const [sending, setSending] = React.useState(false);

  const send = async (event: React.FormEvent) => {
    event.preventDefault();
    setSending(true);
    setError('');
    try {
      await api(reviewsUrl(storeId, productId), { method: 'POST', body: form });
      await onSent();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <Stack component="form" spacing={2} onSubmit={(event) => void send(event)} aria-label={t('reviews.write')}>
      <Typography variant="h6" component="h3">
        {t('reviews.write')}
      </Typography>
      <Stack spacing={0.5}>
        <Typography id="review-rating" variant="body2">
          {t('reviews.yourRating')}
        </Typography>
        <Rating
          name="rating"
          value={form.rating || null}
          onChange={(_, value) => setForm({ ...form, rating: value ?? 0 })}
          aria-labelledby="review-rating"
        />
      </Stack>
      <TextField label={t('reviews.title')} required value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} slotProps={{ htmlInput: { maxLength: 120 } }} />
      <TextField
        label={t('reviews.body')}
        required
        multiline
        minRows={3}
        value={form.body}
        onChange={(event) => setForm({ ...form, body: event.target.value })}
        slotProps={{ htmlInput: { maxLength: 2000 } }}
      />
      {error && <Alert severity="error">{error}</Alert>}
      <Typography variant="hint">{t('reviews.moderationHint')}</Typography>
      <Button type="submit" variant="contained" disabled={sending || !form.rating || !form.title.trim() || !form.body.trim()} sx={{ alignSelf: 'flex-start' }}>
        {t('reviews.send')}
      </Button>
    </Stack>
  );
}

function Viewer({ data, storeId, productId, onSent }: { data: Reviews; storeId: string; productId: string; onSent: () => Promise<void> }) {
  const { t } = useTranslation();
  const location = useLocation();
  const { viewer } = data;
  if (!viewer.signed_in) {
    return (
      <Typography variant="body2">
        <Button href={accountLoginUrl(storeId, `${location.pathname}#reviews`)} size="small">
          {t('reviews.signInToWrite')}
        </Button>
      </Typography>
    );
  }
  return (
    <Stack spacing={2}>
      {viewer.review?.status === 'pending' && <Alert severity="info">{t('reviews.pending')}</Alert>}
      {viewer.review?.status === 'approved' && <Alert severity="success">{t('reviews.published')}</Alert>}
      {viewer.review?.status === 'rejected' && <Alert severity="warning">{t('reviews.rejected', { reason: viewer.review.rejection_reason })}</Alert>}
      {viewer.can_review && <ReviewForm storeId={storeId} productId={productId} onSent={onSent} />}
      {!viewer.can_review && !viewer.review && <Typography variant="hint">{t('reviews.onlyBuyers')}</Typography>}
    </Stack>
  );
}

/** Published reviews of a product and the signed-in buyer's own review or form (plan U3.11). */
export default function ProductReviews({ product, storeId }: { product: CatalogProduct; storeId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [page, setPage] = React.useState(1);
  const queryKey = ['storefront', storeId, 'reviews', product.id, page];
  const query = useQuery({ queryKey, queryFn: () => api<Reviews>(`${reviewsUrl(storeId, product.id)}?page=${page}`) });
  const data = query.data;
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['storefront', storeId, 'reviews', product.id] });

  return (
    <Stack component="section" id="reviews" aria-labelledby="reviews-title" spacing={3} sx={{ mt: 6 }}>
      <Divider />
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ alignItems: { sm: 'center' }, justifyContent: 'space-between' }}>
        <Typography id="reviews-title" variant="h5" component="h2">
          {t('reviews.title_section', { count: data?.count ?? 0 })}
        </Typography>
        {data && <RatingSummary rating={{ average: data.average, count: data.count }} size="medium" />}
      </Stack>
      <QueryError error={query.error} onRetry={() => void query.refetch()} />
      {data && (
        <>
          <Viewer data={data} storeId={storeId} productId={product.id} onSent={refresh} />
          {data.count === 0 && <Typography variant="body2">{t('reviews.none')}</Typography>}
          <Stack spacing={3} component="ul" sx={{ listStyle: 'none', p: 0, m: 0 }}>
            {data.results.map((review) => (
              <Stack key={review.id} component="li" spacing={1}>
                <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                  <Rating value={review.rating} readOnly size="small" aria-label={t('reviews.stars', { count: review.rating })} />
                  <Typography variant="subtitle1" component="h3">
                    {review.title}
                  </Typography>
                </Stack>
                <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                  <Typography variant="body2" color="textSecondary">
                    {review.author_name || t('reviews.anonymous')} · {formatDate(review.created_at)}
                  </Typography>
                  {review.verified && <Chip size="small" variant="outlined" icon={<VerifiedOutlinedIcon />} label={t('reviews.verified')} />}
                </Stack>
                <Typography sx={{ whiteSpace: 'pre-line' }}>{review.body}</Typography>
                {review.reply && (
                  <ReplyBox>
                    <Typography variant="subtitle2">{t('reviews.storeReply')}</Typography>
                    <Typography variant="body2" sx={{ whiteSpace: 'pre-line' }}>
                      {review.reply}
                    </Typography>
                  </ReplyBox>
                )}
              </Stack>
            ))}
          </Stack>
          {data.pages > 1 && <Pagination count={data.pages} page={page} onChange={(_, value) => setPage(value)} />}
        </>
      )}
    </Stack>
  );
}
