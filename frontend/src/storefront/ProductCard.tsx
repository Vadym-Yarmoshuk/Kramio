import * as React from 'react';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardActionArea from '@mui/material/CardActionArea';
import CardActions from '@mui/material/CardActions';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import AddShoppingCartOutlinedIcon from '@mui/icons-material/AddShoppingCartOutlined';
import ImageOutlinedIcon from '@mui/icons-material/ImageOutlined';
import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { storePath } from './storeAddress';
import useNotifications from '../hooks/useNotifications/useNotifications';
import { MediaPlaceholder } from '../theme/layout';
import { formatMoney } from '../utils/format';
import { imageSrcSet, imageUrl } from '../utils/images';
import { type CatalogProduct, type CatalogVariant, useCartMutations } from './api';
import RatingSummary from './RatingSummary';

export function variantLabel(variant: CatalogVariant) {
  return Object.values(variant.attributes).filter(Boolean).join(' · ') || variant.sku;
}

/** Variants in the store's order of attribute values (S before M), then as listed. */
export function orderedVariants(product: CatalogProduct) {
  const rank = (variant: CatalogProduct['variants'][number]) =>
    (product.options ?? []).map((option) => {
      const index = option.values.indexOf(variant.attributes[option.code] ?? '');
      return index < 0 ? option.values.length : index;
    });
  return product.variants.toSorted((a, b) => {
    const [left, right] = [rank(a), rank(b)];
    const differs = left.findIndex((value, index) => value !== right[index]);
    return differs < 0 ? 0 : left[differs] - right[differs];
  });
}

/** Variant picker + add-to-cart, shared by the product grid and the product page. */
export function useVariantSelection(product: CatalogProduct, storeId: string, onAdded: () => void) {
  const { t } = useTranslation();
  const notifications = useNotifications();
  const { add } = useCartMutations(storeId);
  const [variantId, setVariantId] = React.useState(() => {
    const variants = orderedVariants(product);
    return (variants.find((item) => item.available) ?? variants[0])?.id ?? '';
  });
  const variant = product.variants.find((item) => item.id === variantId);
  const addToCart = () =>
    variant &&
    add.mutate(
      { variantId: variant.id },
      {
        onSuccess: () => {
          notifications.show(t('storefront.added', { name: product.name }), { severity: 'success', autoHideDuration: 2500, actionText: t('storefront.viewCart'), onAction: onAdded });
        },
        onError: (error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 5000 }),
      },
    );
  return { variant, variantId, setVariantId, addToCart, adding: add.isPending };
}

export default function ProductCard({ product, storeId, onAdded }: { product: CatalogProduct; storeId: string; onAdded: () => void }) {
  const { t } = useTranslation();
  const { variant, variantId, setVariantId, addToCart, adding } = useVariantSelection(product, storeId, onAdded);
  const image = product.images[0];
  const href = storePath(storeId, `product/${product.slug}`);

  return (
    <Card variant="outlined" sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      {/* The product name below is the link for keyboards and screen readers; this one repeats it for the mouse. */}
      <CardActionArea component={Link} nativeButton={false} to={href} tabIndex={-1} aria-hidden>
        {image ? (
          <Box
            component="img"
            src={imageUrl(image.url, 640)}
            srcSet={imageSrcSet(image.url)}
            sizes="(max-width: 600px) 100vw, (max-width: 900px) 50vw, 400px"
            alt={image.alt_text}
            loading="lazy"
            sx={{ width: '100%', height: 220, objectFit: 'cover', display: 'block' }}
          />
        ) : (
          <MediaPlaceholder sx={{ height: 220 }}>
            <ImageOutlinedIcon color="disabled" sx={{ fontSize: 48 }} />
          </MediaPlaceholder>
        )}
      </CardActionArea>
      <CardContent sx={{ flex: 1 }}>
        <Typography variant="overline">
          {t(`products.types.${product.product_type}`)}
        </Typography>
        <Typography variant="h6" component={Link} to={href} color="textPrimary" sx={{ display: 'block', textDecoration: 'none' }}>
          {product.name}
        </Typography>
        <RatingSummary rating={product.rating} />
        {product.variants.length > 1 && (
          <TextField select fullWidth size="small" value={variantId} onChange={(event) => setVariantId(event.target.value)} sx={{ mt: 1.5 }} aria-label={t('storefront.chooseVariant')}>
            {product.variants.map((option) => (
              <MenuItem key={option.id} value={option.id}>
                {variantLabel(option)}
                {!option.available && ` · ${t('storefront.outOfStock')}`}
              </MenuItem>
            ))}
          </TextField>
        )}
        <Stack direction="row" sx={{ mt: 2, justifyContent: 'space-between', alignItems: 'center' }}>
          <Typography variant="h6">{variant ? formatMoney(variant.price, variant.currency) : '—'}</Typography>
          {variant && (
            <Chip size="small" variant="outlined" color={variant.available ? 'success' : 'default'} label={variant.available ? t('storefront.inStock') : t('storefront.outOfStock')} />
          )}
        </Stack>
      </CardContent>
      <CardActions sx={{ px: 2, pb: 2 }}>
        <Button fullWidth variant="contained" startIcon={<AddShoppingCartOutlinedIcon />} disabled={!variant?.available || adding} onClick={addToCart}>
          {variant?.available ? t('storefront.addToCart') : t('storefront.outOfStock')}
        </Button>
      </CardActions>
    </Card>
  );
}
