import * as React from 'react';
import Box from '@mui/material/Box';
import Breadcrumbs from '@mui/material/Breadcrumbs';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import CircularProgress from '@mui/material/CircularProgress';
import Container from '@mui/material/Container';
import Grid from '@mui/material/Grid';
import Link from '@mui/material/Link';
import Stack from '@mui/material/Stack';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';
import AddShoppingCartOutlinedIcon from '@mui/icons-material/AddShoppingCartOutlined';
import ImageOutlinedIcon from '@mui/icons-material/ImageOutlined';
import { Link as RouterLink, useOutletContext, useParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import QueryError from '../components/QueryError';
import { formatMoney } from '../utils/format';
import { type CatalogProduct, useCatalogProduct } from './api';
import { useVariantSelection, variantLabel } from './ProductCard';
import type { StorefrontOutletContext } from './StorefrontLayout';

function ProductDetails({ product, storeId }: { product: CatalogProduct; storeId: string }) {
  const { t } = useTranslation();
  const { openCart } = useOutletContext<StorefrontOutletContext>();
  const { variant, variantId, setVariantId, addToCart, adding } = useVariantSelection(product, storeId, openCart);
  const [imageIndex, setImageIndex] = React.useState(0);
  const image = product.images[imageIndex];

  React.useEffect(() => {
    document.title = product.name;
  }, [product.name]);

  return (
    <Grid container spacing={4}>
      <Grid size={{ xs: 12, md: 6 }}>
        {image ? (
          <Box component="img" src={image.url} alt={image.alt_text} sx={{ width: '100%', aspectRatio: '1', objectFit: 'cover', borderRadius: 2 }} />
        ) : (
          <Box sx={{ aspectRatio: '1', display: 'grid', placeItems: 'center', bgcolor: 'action.hover', borderRadius: 2 }}>
            <ImageOutlinedIcon color="disabled" sx={{ fontSize: 64 }} />
          </Box>
        )}
        {product.images.length > 1 && (
          <Stack direction="row" spacing={1} sx={{ mt: 1, overflowX: 'auto' }}>
            {product.images.map((item, index) => (
              <Box
                key={item.id}
                component="button"
                onClick={() => setImageIndex(index)}
                aria-label={item.alt_text}
                sx={{
                  width: 72,
                  height: 72,
                  p: 0,
                  border: 2,
                  borderColor: index === imageIndex ? 'primary.main' : 'transparent',
                  borderRadius: 1,
                  cursor: 'pointer',
                  backgroundImage: `url(${item.url})`,
                  backgroundSize: 'cover',
                  flexShrink: 0,
                }}
              />
            ))}
          </Stack>
        )}
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Stack spacing={2}>
          <Typography variant="overline" sx={{ color: 'text.secondary' }}>
            {t(`products.types.${product.product_type}`)}
          </Typography>
          <Typography variant="h3" component="h1">
            {product.name}
          </Typography>
          <Stack direction="row" spacing={2} sx={{ alignItems: 'center' }}>
            <Typography variant="h4">{variant ? formatMoney(variant.price, variant.currency) : '—'}</Typography>
            {variant && (
              <Chip variant="outlined" color={variant.available ? 'success' : 'default'} label={variant.available ? t('storefront.inStock') : t('storefront.outOfStock')} />
            )}
          </Stack>
          <Typography variant="caption" sx={{ color: 'text.secondary' }}>
            {t('storefront.vatIncluded')}
          </Typography>
          {product.variants.length > 1 && (
            <ToggleButtonGroup exclusive value={variantId} onChange={(_, value: string | null) => value && setVariantId(value)} sx={{ flexWrap: 'wrap' }}>
              {product.variants.map((option) => (
                <ToggleButton key={option.id} value={option.id} disabled={!option.available}>
                  {variantLabel(option)}
                </ToggleButton>
              ))}
            </ToggleButtonGroup>
          )}
          <Button size="large" variant="contained" startIcon={<AddShoppingCartOutlinedIcon />} disabled={!variant?.available || adding} onClick={addToCart}>
            {variant?.available ? t('storefront.addToCart') : t('storefront.outOfStock')}
          </Button>
          <Typography sx={{ whiteSpace: 'pre-line' }}>{product.description}</Typography>
        </Stack>
      </Grid>
    </Grid>
  );
}

export default function ProductPage() {
  const { t } = useTranslation();
  const { storeId = '', slug = '' } = useParams();
  const productQuery = useCatalogProduct(storeId, slug);

  return (
    <Container maxWidth="lg" sx={{ pb: 8 }}>
      <Breadcrumbs sx={{ mb: 3 }}>
        <Link component={RouterLink} to={`/store/${storeId}`} underline="hover" color="inherit">
          {t('storefront.allProducts')}
        </Link>
        <Typography sx={{ color: 'text.primary' }}>{productQuery.data?.name ?? '…'}</Typography>
      </Breadcrumbs>
      <QueryError error={productQuery.error} />
      {productQuery.isPending && <CircularProgress />}
      {productQuery.data && <ProductDetails product={productQuery.data} storeId={storeId} />}
    </Container>
  );
}
