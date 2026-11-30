import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { ProductAttribute } from '../../../api/types';
import { useSession } from '../../../session/SessionProvider';

/** The store's attribute definitions (Store settings → Attributes). */
export function useStoreAttributes(storeId: string | null | undefined) {
  const { organization } = useSession();
  return useQuery({
    queryKey: ['org', organization?.id, 'attributes', storeId],
    queryFn: () => api<ProductAttribute[]>(`/api/v1/stores/${storeId}/attributes/`),
    enabled: !!storeId,
  });
}

/** Split stored values into the defined attributes of a level and the other (free) keys. */
export function splitAttributes(values: Record<string, string>, attributes: ProductAttribute[], level: 'product' | 'variant') {
  const codes = new Set(attributes.filter((attribute) => attribute.level === level).map((attribute) => attribute.code));
  const defined: Record<string, string> = {};
  const other: Record<string, string> = {};
  for (const [key, value] of Object.entries(values)) (codes.has(key) ? defined : other)[key] = value;
  return { defined, other };
}

/** One select per defined attribute of the level; an empty choice removes the value. */
export default function AttributeFields({
  attributes,
  level,
  values,
  onChange,
  disabled = false,
}: {
  attributes: ProductAttribute[];
  level: 'product' | 'variant';
  values: Record<string, string>;
  onChange: (values: Record<string, string>) => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation();
  const shown = attributes.filter((attribute) => attribute.level === level);
  if (shown.length === 0) return null;
  return (
    <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} useFlexGap sx={{ flexWrap: 'wrap' }}>
      {shown.map((attribute) => (
        <TextField
          key={attribute.code}
          select
          label={attribute.name}
          disabled={disabled}
          value={values[attribute.code] ?? ''}
          onChange={(event) => onChange({ ...values, [attribute.code]: event.target.value })}
          sx={{ minWidth: 180 }}
        >
          <MenuItem value="">{t('attributes.none')}</MenuItem>
          {(attribute.values ?? []).map((item) => (
            <MenuItem key={item.value} value={item.value}>
              {item.value}
            </MenuItem>
          ))}
        </TextField>
      ))}
    </Stack>
  );
}
