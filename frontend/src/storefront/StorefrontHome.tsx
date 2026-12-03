// Hero background adapted from the MUI Marketing page template (MIT).
import * as React from 'react';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import CircularProgress from '@mui/material/CircularProgress';
import Container from '@mui/material/Container';
import Grid from '@mui/material/Grid';
import InputAdornment from '@mui/material/InputAdornment';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import { useOutletContext, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { useStoreId } from './storeAddress';
import QueryError from '../components/QueryError';
import { HeroBackdrop } from '../theme/layout';
import { type CatalogFilters, type CatalogProduct, PRODUCT_SORTS, type ProductSort, useCatalog, useCategories, useStorefrontStore } from './api';
import { useStoreTitle } from './useStoreTitle';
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
  const filtered = !!filters.q || !!filters.category || Object.keys(filters.attributes ?? {}).length > 0;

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
        <Typography variant="hint" sx={{ textAlign: 'center', py: 8 }}>{filtered ? t('storefront.noResults') : t('storefront.noProducts')}</Typography>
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
  const storeId = useStoreId();
  useStoreTitle(storeId);
  const storeQuery = useStorefrontStore(storeId);
  const categoriesQuery = useCategories(storeId);
  const [params, setParams] = useSearchParams();
  const q = params.get('q') ?? '';
  const category = params.get('category') ?? '';
  const requestedSort = params.get('sort') ?? '';
  const sort: ProductSort | '' = (PRODUCT_SORTS as readonly string[]).includes(requestedSort) ? (requestedSort as ProductSort) : '';
  // Shown in the list: relevance only makes sense with a search.
  const shownSort: ProductSort = sort && !(sort === 'relevance' && !q) ? sort : q ? 'relevance' : 'name';
  const [search, setSearch] = React.useState(q);
  // attr.<code>=<value> in the address: the chosen attribute values (repeat for more).
  const attributes = React.useMemo(() => {
    const chosen: Record<string, string[]> = {};
    for (const [key, value] of params.entries()) {
      if (key.startsWith('attr.') && value) (chosen[key.slice(5)] ??= []).push(value);
    }
    return chosen;
  }, [params]);
  const filters = React.useMemo(() => ({ q, category, sort, attributes }), [q, category, sort, attributes]);
  // Page 1 is shared with the results below (same query); its facets do not depend on the chosen values.
  const facets = useCatalog(storeId, 1, PAGE_SIZE, filters).data?.facets ?? [];
  const toggleValue = (code: string, value: string) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        const values = next.getAll(`attr.${code}`);
        next.delete(`attr.${code}`);
        for (const item of values.includes(value) ? values.filter((v) => v !== value) : [...values, value]) next.append(`attr.${code}`, item);
        return next;
      },
      { replace: true },
    );
  const clearValues = () =>
    setParams(
      (current) => new URLSearchParams([...current.entries()].filter(([key]) => !key.startsWith('attr.'))),
      { replace: true },
    );
  const anyChosen = Object.keys(attributes).length > 0;

  const setFilter = React.useCallback(
    (key: 'q' | 'category' | 'sort', value: string) =>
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
      <HeroBackdrop sx={{ mt: -14 }}>
        <Container sx={{ pt: { xs: 18, sm: 22 }, pb: { xs: 6, sm: 8 }, textAlign: 'center' }}>
          <Typography variant="h1" sx={{ fontSize: 'clamp(2.5rem, 8vw, 3.5rem)' }}>
            {storeQuery.data?.name}
          </Typography>
          <Typography variant="hint" sx={{ mt: 2, maxWidth: 560, mx: 'auto' }}>{storeQuery.data?.tagline || t('storefront.tagline')}</Typography>
        </Container>
      </HeroBackdrop>
      <Container maxWidth="lg" sx={{ pb: 8 }}>
        <Stack spacing={2} sx={{ mb: 4 }}>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ maxWidth: 720, width: '100%', alignSelf: 'center' }}>
            <TextField
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder={t('storefront.searchPlaceholder')}
              size="small"
              sx={{ flex: 1 }}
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
            <TextField
              select
              size="small"
              label={t('storefront.sort.label')}
              value={shownSort}
              onChange={(event) => setFilter('sort', event.target.value === (q ? 'relevance' : 'name') ? '' : event.target.value)}
              sx={{ minWidth: 200 }}
            >
              {PRODUCT_SORTS.filter((option) => option !== 'relevance' || q).map((option) => (
                <MenuItem key={option} value={option}>
                  {t(`storefront.sort.${option}`)}
                </MenuItem>
              ))}
            </TextField>
          </Stack>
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
          {facets.length > 0 && (
            <Stack spacing={1} aria-label={t('attributes.filters')} sx={{ alignItems: 'center' }}>
              {facets.map((facet) => (
                <Stack key={facet.code} direction="row" sx={{ flexWrap: 'wrap', gap: 1, justifyContent: 'center', alignItems: 'center' }}>
                  <Typography variant="hint">{facet.name}:</Typography>
                  {facet.values.map((item) => (
                    <Chip
                      key={item.value}
                      variant="outlined"
                      label={`${item.value} (${item.count})`}
                      color={attributes[facet.code]?.includes(item.value) ? 'primary' : 'default'}
                      onClick={() => toggleValue(facet.code, item.value)}
                    />
                  ))}
                </Stack>
              ))}
              {anyChosen && <Chip label={t('attributes.clear')} onDelete={clearValues} onClick={clearValues} />}
            </Stack>
          )}
        </Stack>
        <CatalogResults key={`${q}|${category}|${params.toString()}`} storeId={storeId} filters={filters} />
      </Container>
    </>
  );
}
