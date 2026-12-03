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
import { storePath, useStoreId } from './storeAddress';
import QueryError from '../components/QueryError';
import { MediaPlaceholder, ThumbnailButton } from '../theme/layout';
import { formatMoney } from '../utils/format';
import { imageSrcSet, imageUrl } from '../utils/images';
import { type CatalogProduct, useCatalogProduct } from './api';
import { useVariantSelection, variantLabel } from './ProductCard';
import OptionPickers from './OptionPickers';
import ProductReviews from './ProductReviews';
import RatingSummary from './RatingSummary';
import type { StorefrontOutletContext } from './StorefrontLayout';
import { useStoreTitle } from './useStoreTitle';

function ProductDetails({ product, storeId }: { product: CatalogProduct; storeId: string }) {
  const { t } = useTranslation();
  const { openCart } = useOutletContext<StorefrontOutletContext>();
  const { variant, variantId, setVariantId, addToCart, adding } = useVariantSelection(product, storeId, openCart);
  const [imageIndex, setImageIndex] = React.useState(0);
  const image = product.images[imageIndex];

  useStoreTitle(storeId, product.name);

  return (
    <Grid container spacing={4}>
      <Grid size={{ xs: 12, md: 6 }}>
        {image ? (
          <Box
            component="img"
            src={imageUrl(image.url, 1280)}
            srcSet={imageSrcSet(image.url)}
            sizes="(max-width: 900px) 100vw, 600px"
            alt={image.alt_text}
            sx={{ width: '100%', aspectRatio: '1', objectFit: 'cover', borderRadius: 2 }}
          />
        ) : (
          <MediaPlaceholder sx={{ aspectRatio: '1', borderRadius: 2 }}>
            <ImageOutlinedIcon color="disabled" sx={{ fontSize: 64 }} />
          </MediaPlaceholder>
        )}
        {product.images.length > 1 && (
          <Stack direction="row" spacing={1} sx={{ mt: 1, overflowX: 'auto' }}>
            {product.images.map((item, index) => (
              <ThumbnailButton
                key={item.id}
                type="button"
                onClick={() => setImageIndex(index)}
                aria-label={item.alt_text}
                aria-pressed={index === imageIndex}
                selected={index === imageIndex}
                style={{ backgroundImage: `url(${imageUrl(item.url, 320)})` }}
              />
            ))}
          </Stack>
        )}
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Stack spacing={2}>
          <Typography variant="overline">
            {t(`products.types.${product.product_type}`)}
          </Typography>
          <Typography variant="h3" component="h1">
            {product.name}
          </Typography>
          <RatingSummary rating={product.rating} />
          <Stack direction="row" spacing={2} sx={{ alignItems: 'center' }}>
            <Typography variant="h4">{variant ? formatMoney(variant.price, variant.currency) : '—'}</Typography>
            {variant && (
              <Chip variant="outlined" color={variant.available ? 'success' : 'default'} label={variant.available ? t('storefront.inStock') : t('storefront.outOfStock')} />
            )}
          </Stack>
          <Typography variant="caption">
            {t('storefront.vatIncluded')}
          </Typography>
          {product.attributes.length > 0 && (
            <Typography variant="body2">
              {product.attributes.map((attribute) => `${attribute.name}: ${attribute.value}`).join(' · ')}
            </Typography>
          )}
          {product.options.length > 0 && product.variants.length > 1 && (
            <OptionPickers product={product} variant={variant} onSelect={setVariantId} />
          )}
          {product.options.length === 0 && product.variants.length > 1 && (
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
  const { slug = '' } = useParams();
  const storeId = useStoreId();
  const productQuery = useCatalogProduct(storeId, slug);

  return (
    <Container maxWidth="lg" sx={{ pb: 8 }}>
      <Breadcrumbs sx={{ mb: 3 }}>
        <Link component={RouterLink} to={storePath(storeId)} underline="hover" color="inherit">
          {t('storefront.allProducts')}
        </Link>
        <Typography color="textPrimary">{productQuery.data?.name ?? '…'}</Typography>
      </Breadcrumbs>
      <QueryError error={productQuery.error} />
      {productQuery.isPending && <CircularProgress />}
      {productQuery.data && (
        <>
          <ProductDetails product={productQuery.data} storeId={storeId} />
          <ProductReviews product={productQuery.data} storeId={storeId} />
        </>
      )}
    </Container>
  );
}
