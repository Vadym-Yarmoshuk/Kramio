import * as React from 'react';
import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../api/client';
import { type CheckoutOptions, storefrontBase } from './api';

/** The message for the code field: the server explains why a code does not apply. */
function codeError(error: unknown): string {
  if (error instanceof ApiError && error.payload && typeof error.payload === 'object') {
    const payload = error.payload as { discount_code?: unknown; detail?: unknown };
    const message = payload.discount_code ?? payload.detail;
    if (typeof message === 'string') return message;
  }
  return (error as Error).message;
}

/**
 * Discount code field of the checkout summary. A valid code returns the checkout options
 * with the discount applied; the order sends the code again and the server checks it again.
 */
export default function DiscountCodeForm({
  storeId,
  applied,
  onApplied,
}: {
  storeId: string;
  applied: CheckoutOptions['discount'];
  onApplied: (options: CheckoutOptions | null) => void;
}) {
  const { t } = useTranslation();
  const [code, setCode] = React.useState('');
  const [error, setError] = React.useState('');
  const [busy, setBusy] = React.useState(false);

  if (applied) {
    return (
      <Button size="small" onClick={() => onApplied(null)}>
        {t('checkout.discount.remove', { code: applied.code })}
      </Button>
    );
  }

  const apply = async () => {
    setBusy(true);
    setError('');
    try {
      onApplied(await api<CheckoutOptions>(`${storefrontBase(storeId)}/checkout/discount/`, { method: 'POST', body: { code } }));
      setCode('');
    } catch (applyError) {
      setError(codeError(applyError));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack
      component="form"
      direction="row"
      spacing={1}
      sx={{ alignItems: 'flex-start' }}
      onSubmit={(event: React.FormEvent) => {
        event.preventDefault();
        void apply();
      }}
    >
      <TextField
        size="small"
        fullWidth
        label={t('checkout.discount.label')}
        value={code}
        onChange={(event) => setCode(event.target.value)}
        error={!!error}
        helperText={error || ' '}
        slotProps={{ htmlInput: { maxLength: 40, autoCapitalize: 'characters', spellCheck: false } }}
      />
      <Button type="submit" variant="outlined" disabled={!code.trim() || busy}>
        {t('checkout.discount.apply')}
      </Button>
    </Stack>
  );
}
