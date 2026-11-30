import Stack from '@mui/material/Stack';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';
import { useTranslation } from 'react-i18next';
import type { CatalogProduct, CatalogVariant } from './api';

/**
 * The variant that best fits a choice: it has the chosen value and as many of the other
 * current choices as possible, available variants first.
 */
export function bestVariant(product: CatalogProduct, current: CatalogVariant | undefined, code: string, value: string) {
  const candidates = product.variants.filter((variant) => variant.attributes[code] === value);
  const score = (variant: CatalogVariant) =>
    (variant.available ? 100 : 0) +
    product.options.filter((option) => option.code !== code && variant.attributes[option.code] === current?.attributes[option.code]).length;
  return candidates.toSorted((a, b) => score(b) - score(a))[0];
}

/** One button group per variant attribute (size, colour); values no available variant has are disabled. */
export default function OptionPickers({
  product,
  variant,
  onSelect,
}: {
  product: CatalogProduct;
  variant: CatalogVariant | undefined;
  onSelect: (variantId: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <Stack spacing={1.5}>
      {product.options.map((option) => (
        <Stack key={option.code} spacing={0.5}>
          <Typography variant="subtitle2">{option.name}</Typography>
          <ToggleButtonGroup
            exclusive
            aria-label={t('attributes.choose', { name: option.name })}
            value={variant?.attributes[option.code] ?? null}
            onChange={(_, value: string | null) => {
              if (!value) return;
              const next = bestVariant(product, variant, option.code, value);
              if (next) onSelect(next.id);
            }}
            sx={{ flexWrap: 'wrap' }}
          >
            {option.values.map((value) => {
              const available = product.variants.some((item) => item.available && item.attributes[option.code] === value);
              return (
                <ToggleButton key={value} value={value} disabled={!available} title={available ? undefined : t('attributes.unavailable')}>
                  {value}
                </ToggleButton>
              );
            })}
          </ToggleButtonGroup>
        </Stack>
      ))}
    </Stack>
  );
}
