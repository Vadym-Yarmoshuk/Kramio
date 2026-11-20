// Hero background adapted from the MUI Marketing page template (MIT).
import * as React from 'react';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import Container from '@mui/material/Container';
import Grid from '@mui/material/Grid';
import Typography from '@mui/material/Typography';
import { useOutletContext, useParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import QueryError from '../components/QueryError';
import { type CatalogProduct, useCatalog, useStorefrontStore } from './api';
import ProductCard from './ProductCard';
import type { StorefrontOutletContext } from './StorefrontLayout';

const PAGE_SIZE = 12;

export default function StorefrontHome() {
  const { t } = useTranslation();
  const { storeId = '' } = useParams();
  const { openCart } = useOutletContext<StorefrontOutletContext>();
  const storeQuery = useStorefrontStore(storeId);
  const [page, setPage] = React.useState(1);
  const [products, setProducts] = React.useState<CatalogProduct[]>([]);
  const catalogQuery = useCatalog(storeId, page, PAGE_SIZE);

  // "Load more" keeps earlier pages on screen.
  React.useEffect(() => {
    if (catalogQuery.data) {
      setProducts((current) => (page === 1 ? catalogQuery.data.results : [...current, ...catalogQuery.data.results.filter((item) => !current.some((existing) => existing.id === item.id))]));
    }
  }, [catalogQuery.data, page]);

  return (
    <>
      <Box
        sx={(theme) => ({
          width: '100%',
          mt: -14,
          backgroundRepeat: 'no-repeat',
          backgroundImage: 'radial-gradient(ellipse 80% 50% at 50% -20%, hsl(210, 100%, 90%), transparent)',
          ...theme.applyStyles('dark', {
            backgroundImage: 'radial-gradient(ellipse 80% 50% at 50% -20%, hsl(210, 100%, 16%), transparent)',
          }),
        })}
      >
        <Container sx={{ pt: { xs: 18, sm: 22 }, pb: { xs: 6, sm: 8 }, textAlign: 'center' }}>
          <Typography variant="h1" sx={{ fontSize: 'clamp(2.5rem, 8vw, 3.5rem)' }}>
            {storeQuery.data?.name}
          </Typography>
          <Typography sx={{ color: 'text.secondary', mt: 2, maxWidth: 560, mx: 'auto' }}>{storeQuery.data?.tagline || t('storefront.tagline')}</Typography>
        </Container>
      </Box>
      <Container maxWidth="lg" sx={{ pb: 8 }}>
        <QueryError error={catalogQuery.error} onRetry={() => void catalogQuery.refetch()} />
        {catalogQuery.isPending && page === 1 ? (
          <Box sx={{ display: 'grid', placeItems: 'center', py: 8 }}>
            <CircularProgress />
          </Box>
        ) : products.length === 0 && !catalogQuery.error ? (
          <Typography sx={{ textAlign: 'center', color: 'text.secondary', py: 8 }}>{t('storefront.noProducts')}</Typography>
        ) : (
          <Grid container spacing={3}>
            {products.map((product) => (
              <Grid key={product.id} size={{ xs: 12, sm: 6, md: 4 }}>
                <ProductCard product={product} storeId={storeId} onAdded={openCart} />
              </Grid>
            ))}
          </Grid>
        )}
        {catalogQuery.data && products.length < catalogQuery.data.count && (
          <Box sx={{ textAlign: 'center', mt: 4 }}>
            <Button variant="outlined" disabled={catalogQuery.isFetching} onClick={() => setPage(page + 1)}>
              {t('storefront.loadMore')}
            </Button>
          </Box>
        )}
      </Container>
    </>
  );
}
