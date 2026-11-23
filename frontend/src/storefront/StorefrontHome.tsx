// Hero background adapted from the MUI Marketing page template (MIT).
import * as React from 'react';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import CircularProgress from '@mui/material/CircularProgress';
import Container from '@mui/material/Container';
import Grid from '@mui/material/Grid';
import InputAdornment from '@mui/material/InputAdornment';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import { useOutletContext, useParams, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import QueryError from '../components/QueryError';
import { type CatalogFilters, type CatalogProduct, useCatalog, useCategories, useStorefrontStore } from './api';
import ProductCard from './ProductCard';
import type { StorefrontOutletContext } from './StorefrontLayout';

const PAGE_SIZE = 12;

/** Product grid with "Load more". Remounted (page 1) whenever the filters change. */
function CatalogResults({ storeId, filters }: { storeId: string; filters: CatalogFilters }) {
  const { t } = useTranslation();
  const { openCart } = useOutletContext<StorefrontOutletContext>();
  const [page, setPage] = React.useState(1);
  const [products, setProducts] = React.useState<CatalogProduct[]>([]);
  const catalogQuery = useCatalog(storeId, page, PAGE_SIZE, filters);
  const filtered = !!filters.q || !!filters.category;

  // "Load more" keeps earlier pages on screen.
  React.useEffect(() => {
    if (catalogQuery.data) {
      setProducts((current) => (page === 1 ? catalogQuery.data.results : [...current, ...catalogQuery.data.results.filter((item) => !current.some((existing) => existing.id === item.id))]));
    }
  }, [catalogQuery.data, page]);

  return (
    <>
      <QueryError error={catalogQuery.error} onRetry={() => void catalogQuery.refetch()} />
      {catalogQuery.isPending && page === 1 ? (
        <Box sx={{ display: 'grid', placeItems: 'center', py: 8 }}>
          <CircularProgress />
        </Box>
      ) : products.length === 0 && !catalogQuery.error ? (
        <Typography sx={{ textAlign: 'center', color: 'text.secondary', py: 8 }}>{filtered ? t('storefront.noResults') : t('storefront.noProducts')}</Typography>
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
    </>
  );
}

export default function StorefrontHome() {
  const { t } = useTranslation();
  const { storeId = '' } = useParams();
  const storeQuery = useStorefrontStore(storeId);
  const categoriesQuery = useCategories(storeId);
  const [params, setParams] = useSearchParams();
  const q = params.get('q') ?? '';
  const category = params.get('category') ?? '';
  const [search, setSearch] = React.useState(q);

  const setFilter = React.useCallback(
    (key: 'q' | 'category', value: string) =>
      setParams(
        (current) => {
          const next = new URLSearchParams(current);
          if (value) next.set(key, value);
          else next.delete(key);
          return next;
        },
        { replace: true },
      ),
    [setParams],
  );

  // Search after a short pause in typing.
  React.useEffect(() => {
    const timer = window.setTimeout(() => {
      if (search.trim() !== q) setFilter('q', search.trim());
    }, 300);
    return () => window.clearTimeout(timer);
  }, [search, q, setFilter]);

  const categories = (categoriesQuery.data ?? []).filter((item) => item.product_count > 0);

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
        <Stack spacing={2} sx={{ mb: 4 }}>
          <TextField
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={t('storefront.searchPlaceholder')}
            size="small"
            sx={{ maxWidth: 480, width: '100%', alignSelf: 'center' }}
            slotProps={{
              htmlInput: { 'aria-label': t('storefront.search'), maxLength: 100 },
              input: {
                startAdornment: (
                  <InputAdornment position="start">
                    <SearchRoundedIcon fontSize="small" />
                  </InputAdornment>
                ),
              },
            }}
          />
          {categories.length > 0 && (
            <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1, justifyContent: 'center' }}>
              <Chip label={t('storefront.allCategories')} color={category ? 'default' : 'primary'} onClick={() => setFilter('category', '')} />
              {categories.map((item) => (
                <Chip
                  key={item.id}
                  label={item.name}
                  color={category === item.slug ? 'primary' : 'default'}
                  onClick={() => setFilter('category', category === item.slug ? '' : item.slug)}
                />
              ))}
            </Stack>
          )}
        </Stack>
        <CatalogResults key={`${q}|${category}`} storeId={storeId} filters={{ q, category }} />
      </Container>
    </>
  );
}
